"""Driver tests against fake chips that behave like the datasheets describe (registers, FIFOs,
bit formats). They prove the parsing, FIFO handling and windowing logic; the real chips still
need a check with `python3 -m prodrome.jetson_sensors --check` on the Jetson."""
import numpy as np
import pytest

from prodrome.jetson_sensors import MAX30101, TMP117, LSM6DSO, MAX30003, Station, build_window
from prodrome.simulate import simulate_window
from prodrome.signals import extract_features


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


class FakeBus:
    """I2C bus with fake chips, which produce samples as the fake clock advances."""

    def __init__(self, clock, sig, present=("ppg", "t_core", "t_periph", "imu")):
        self.clock, self.sig, self.present = clock, sig, set(present)
        self.ppg_fifo, self.imu_fifo = [], []
        self.ppg_n = self.imu_n = 0
        self.ppg_ovf = 0
        self.regs = {}

    # chips generate samples up to "now"
    def _advance(self):
        t = self.clock()
        n = int(t * 100)
        while self.ppg_n < n:
            i = self.ppg_n % len(self.sig["ppg_ir"])
            red = int(self.sig["ppg_red"][i] * 100000) & 0x3FFFF
            ir = int(self.sig["ppg_ir"][i] * 100000) & 0x3FFFF
            if len(self.ppg_fifo) >= 32:
                self.ppg_fifo.pop(0)
                self.ppg_ovf += 1
            self.ppg_fifo.append((red, ir))
            self.ppg_n += 1
        n = int(t * 52)
        while self.imu_n < n:
            k = int(self.imu_n / 52 * 50) % len(self.sig["acc"])
            self.imu_fifo.append(np.round(self.sig["acc"][k] / LSM6DSO.G_PER_LSB).astype("<i2"))
            self.imu_n += 1

    def read(self, addr, reg, n):
        self._advance()
        if addr == 0x57 and "ppg" in self.present:
            if reg == MAX30101.R_ID:
                return bytes([0x15])
            if reg == MAX30101.R_WR:
                return bytes([len(self.ppg_fifo) & 0x1F])
            if reg == MAX30101.R_RD:
                return bytes([0])
            if reg == MAX30101.R_OVF:
                v, self.ppg_ovf = min(self.ppg_ovf, 31), 0
                return bytes([v])
            if reg == MAX30101.R_DATA:
                red, ir = self.ppg_fifo.pop(0)
                return bytes([(red >> 16) & 3, (red >> 8) & 255, red & 255, (ir >> 16) & 3, (ir >> 8) & 255, ir & 255])
        if addr in (0x48, 0x49) and ("t_core" if addr == 0x48 else "t_periph") in self.present:
            if reg == 0x0F:
                return bytes([0x01, 0x17])
            c = self.sig["t_core" if addr == 0x48 else "t_periph"][0]
            raw = int(round(c / 0.0078125)) & 0xFFFF
            return bytes([raw >> 8, raw & 255])
        if addr == 0x6B and "imu" in self.present:
            if reg == LSM6DSO.R_WHO:
                return bytes([0x6C])
            if reg == LSM6DSO.R_ST1:
                n = len(self.imu_fifo)
                return bytes([n & 255, (n >> 8) & 3])
            if reg == LSM6DSO.R_OUT:
                xyz = self.imu_fifo.pop(0)
                return bytes([0x02 << 3]) + xyz.tobytes()
        raise OSError(121, "Remote I/O error")          # what smbus2 raises for a missing device

    def write(self, addr, reg, data):
        if addr == 0x57 and reg == MAX30101.R_WR:
            self.ppg_fifo.clear()
        self.regs[(addr, reg)] = list(data)


class FakeSPI:
    """MAX30003: 24-bit FIFO words = 18-bit sample << 6 | ETAG << 3."""

    def __init__(self, clock, sig):
        self.clock, self.sig = clock, sig
        self.fifo, self.n = [], 0
        self.overflowed = False

    def _advance(self):
        n = int(self.clock() * 256)
        while self.n < n:
            i = int(self.n / 256 * 250) % len(self.sig["ecg"])
            if len(self.fifo) >= 32:
                self.overflowed = True
            else:
                self.fifo.append(int(self.sig["ecg"][i] * 20000))
            self.n += 1

    def xfer(self, data):
        self._advance()
        reg, rd = data[0] >> 1, data[0] & 1
        if not rd:
            if reg == MAX30003.R_FIFO_RST:
                self.fifo.clear()
                self.overflowed = False
            return bytes(4)
        if reg == MAX30003.R_INFO:
            w = 0x5 << 20
        elif reg == MAX30003.R_FIFO:
            if self.overflowed:
                w = 0x7 << 3
            elif not self.fifo:
                w = 0x6 << 3
            else:
                v = self.fifo.pop(0) & 0x3FFFF
                w = (v << 6) | ((0x2 if not self.fifo else 0x0) << 3)
        else:
            w = 0
        return bytes([0, (w >> 16) & 255, (w >> 8) & 255, w & 255])


def _station(present=("ppg", "t_core", "t_periph", "imu"), ecg=True, hr=72, rr=16, spo2=97):
    clk = Clock()
    sig = simulate_window(hr=hr, resp_rate=rr, spo2=spo2, t_core=37.2, t_periph=32.5, seed=4)
    st = Station(FakeBus(clk, sig, present), FakeSPI(clk, sig) if ecg else None)
    res = st.check()
    st.setup()
    return st, clk, res


def test_check_reports_each_chip():
    st, clk, res = _station(present=("ppg", "t_core", "imu"), ecg=False)
    assert res["ppg"] is True and res["t_core"] is True and res["imu"] is True
    assert res["t_periph"] is False                       # not wired: OSError -> reported, not crashed
    assert res["ecg"] == "bus not available"


def test_full_window_gives_correct_vitals():
    st, clk, _ = _station(hr=72, rr=16, spo2=97)
    win = st.record_window(clock=clk, sleep=clk.sleep)
    assert win["ecg"].shape == (7500,) and win["ppg_ir"].shape == (3000,) and win["acc"].shape == (1500, 3)
    assert win["missing"] == [] and max(win["channel_loss"].values()) < 0.05
    f, q = extract_features(win)
    assert abs(f["hr"] - 72) < 3
    assert abs(f["resp_rate"] - 16) < 1.5
    assert abs(f["spo2"] - 97) < 1.5
    assert abs(f["t_core"] - 37.2) < 0.05 and abs(f["t_periph"] - 32.5) < 0.05
    assert min(q.values()) > 0.6


def test_missing_sensor_is_flagged_not_fatal():
    st, clk, _ = _station(present=("ppg", "t_core", "t_periph"), ecg=True)     # IMU unplugged
    win = st.record_window(clock=clk, sleep=clk.sleep)
    assert set(win["missing"]) == {"acc_x", "acc_y", "acc_z"}
    from prodrome.protocol import quality_penalty
    assert quality_penalty(win)["imu"] == 0.0 and quality_penalty(win)["ecg"] == 1.0


def test_slow_polling_overflow_shows_up_as_loss():
    """Polling every 0.5 s lets the 32-sample PPG FIFO (0.32 s at 100 Hz) overflow."""
    st, clk, _ = _station()
    win = st.record_window(clock=clk, sleep=clk.sleep, poll_s=0.5)
    assert win["channel_loss"]["ppg_ir"] > 0.2
    from prodrome.protocol import quality_penalty
    assert quality_penalty(win)["ppg"] < 0.5


def test_negative_temperature_and_18bit_sign():
    clk = Clock()

    class B:
        def read(self, addr, reg, n):
            return bytes([0xFF, 0x80])                    # -128 LSB = -1.0 C

    assert TMP117(B(), 0x48).read() == -1.0
    sig = {"ecg": np.array([-1.0])}
    spi = FakeSPI(clk, sig)
    clk.t = 0.01
    x = MAX30003(spi).read()
    assert len(x) >= 1 and x[0] < 0


def test_build_window_from_uneven_reads():
    """FIFO reads arrive in uneven chunks; the window is still evenly sampled at target rates."""
    t = np.arange(52 * 30) / 52
    acc = np.stack([np.zeros_like(t), np.zeros_like(t), 1 + 0.01 * np.sin(2 * np.pi * 0.25 * t)], -1)
    chunks = np.split(acc, [7, 20, 21, 400, 900])
    w = build_window({"acc": chunks, "ecg": [], "ppg_ir": [], "ppg_red": [], "t_core": [], "t_periph": []})
    assert w["acc"].shape == (1500, 3) and w["channel_loss"]["acc_z"] == 0.0
    assert "ecg" in w["missing"]
