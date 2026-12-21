"""MPU-6050 and MAX32664 (SparkFun SEN-15219) drivers against fake chips that follow their datasheets,
and the station switching to them when the first-choice boards are not wired."""
import numpy as np

from prodrome.drivers import MPU6050, MAX32664
from prodrome.jetson_sensors import Station
from prodrome.signals import extract_features
from prodrome.simulate import simulate_window
from test_jetson_sensors import Clock, FakeBus


class NewChipsBus(FakeBus):
    """FakeBus without the MAX30101/LSM6DSO, plus an MPU-6050 at 0x68 and a MAX32664 hub at 0x55."""

    def __init__(self, clock, sig, mpu=True, hub=True):
        super().__init__(clock, sig, present=("t_core", "t_periph"))
        self.mpu, self.hub = mpu, hub
        self.mpu_fifo, self.mpu_n, self.mpu_on = bytearray(), 0, False
        self.hub_fifo, self.hub_n, self.hub_on = [], 0, False
        self.hub_out = b"\x00"
        self.cmds = []

    def _gen(self):
        t = self.clock()
        if self.mpu_on:
            while self.mpu_n < int(t * 50):
                xyz = self.sig["acc"][self.mpu_n % len(self.sig["acc"])]
                self.mpu_fifo += np.round(xyz / MPU6050.G_PER_LSB).astype(">i2").tobytes()
                self.mpu_n += 1
        if self.hub_on:
            while self.hub_n < int(t * 100):
                i = self.hub_n % len(self.sig["ppg_ir"])
                ir, red = int(self.sig["ppg_ir"][i] * 100000), int(self.sig["ppg_red"][i] * 100000)
                s = ir.to_bytes(3, "big") + red.to_bytes(3, "big") + bytes(6)
                s += (725).to_bytes(2, "big") + bytes([98]) + (971).to_bytes(2, "big") + bytes([3])
                self.hub_fifo.append(s)
                self.hub_n += 1

    # register-style access (MPU-6050)
    def read(self, addr, reg, n):
        if addr == 0x68 and self.mpu:
            self._gen()
            if reg == MPU6050.R_WHO:
                return bytes([0x68])
            if reg == MPU6050.R_INT_STATUS:
                return bytes([0x10 if len(self.mpu_fifo) > 1024 else 0])
            if reg == MPU6050.R_FIFO_CNT:
                return len(self.mpu_fifo).to_bytes(2, "big")
            if reg == MPU6050.R_FIFO:
                out, self.mpu_fifo = bytes(self.mpu_fifo[:n]), self.mpu_fifo[n:]
                return out
            return bytes(n)
        return super().read(addr, reg, n)

    def write(self, addr, reg, data):
        if addr == 0x68:
            if reg == MPU6050.R_FIFO_EN and data[0] & 0x08:
                self.mpu_on, self.mpu_n = True, int(self.clock() * 50)
            if reg == MPU6050.R_USER_CTRL and data[0] & 0x04:
                self.mpu_fifo = bytearray()
        super().write(addr, reg, data)

    # command-style access (MAX32664)
    def write_raw(self, addr, data):
        if addr != 0x55 or not self.hub:
            raise OSError(121, "Remote I/O error")
        fam, idx = data[0], data[1]
        self.cmds.append(tuple(data))
        self._gen()
        if (fam, idx) == (0x02, 0x00):
            self.hub_out = b"\x00\x00"                         # status ok, application mode
        elif (fam, idx) == (0x44, 0x03):
            self.hub_on, self.hub_n = True, int(self.clock() * 100)
            self.hub_out = b"\x00"
        elif (fam, idx) == (0x12, 0x00):
            self.hub_out = bytes([0, min(len(self.hub_fifo), 255)])
        elif (fam, idx) == (0x12, 0x01):
            take, self.hub_fifo = self.hub_fifo[:32], self.hub_fifo[32:]
            self.hub_out = b"\x00" + b"".join(take)
        else:
            self.hub_out = b"\x00"

    def read_raw(self, addr, n):
        return (self.hub_out + bytes(n))[:n]


class FakeGPIO:
    def __init__(self):
        self.log = []

    def out(self, pin, value):
        self.log.append((pin, value))


def test_mpu6050_reads_fifo_in_g():
    clk = Clock()
    sig = simulate_window(hr=70, resp_rate=15, seed=1)
    bus = NewChipsBus(clk, sig, hub=False)
    m = MPU6050(bus)
    assert m.probe()
    m.setup()
    clk.sleep(2.0)
    a = m.read()
    assert a.shape == (100, 3)
    assert np.allclose(a, sig["acc"][:100], atol=2 * MPU6050.G_PER_LSB)


def test_max32664_hub_parses_raw_and_algorithm_values():
    clk = Clock()
    sig = simulate_window(hr=72, spo2=97, seed=2)
    bus, gpio = NewChipsBus(clk, sig, mpu=False), FakeGPIO()
    h = MAX32664(bus, gpio, sleep=clk.sleep)
    assert h.probe()
    assert gpio.log[:3] == [(29, 1), (31, 0), (31, 1)]          # MFIO high during reset -> application mode
    h.setup()
    assert (0x10, 0x00, 0x03) in bus.cmds and (0x44, 0x03, 0x01) in bus.cmds
    while len(h.read()[1]):                                       # drain what built up during setup
        pass
    clk.sleep(0.25)
    red, ir = h.read()
    assert 24 <= len(ir) <= 27                                       # 0.25 s at 100 Hz (+ command delays)
    i0 = list((sig["ppg_ir"] * 100000).astype(int)).index(int(ir[0]))
    assert np.array_equal(ir[:5], (sig["ppg_ir"][i0:i0 + 5] * 100000).astype(int))
    assert np.array_equal(red[:5], (sig["ppg_red"][i0:i0 + 5] * 100000).astype(int))
    assert h.hr == 72.5 and h.spo2 == 97.1 and h.confidence == 98


def test_station_falls_back_to_new_boards_and_gives_vitals():
    clk = Clock()
    sig = simulate_window(hr=72, resp_rate=16, spo2=97, t_core=37.2, t_periph=32.5, seed=4)
    st = Station(NewChipsBus(clk, sig), None, gpio=FakeGPIO())
    st.alternatives["ppg"][0].sleep = clk.sleep
    res = st.check()
    assert res["ppg"] is True and res["imu"] is True
    assert st.describe() == {"ppg": "MAX32664", "imu": "MPU6050", "t_core": "TMP117", "t_periph": "TMP117"}
    st.setup()
    win = st.record_window(clock=clk, sleep=clk.sleep)
    assert win["ppg_ir"].shape == (3000,) and win["acc"].shape == (1500, 3)
    assert max(v for k, v in win["channel_loss"].items() if k != "ecg") < 0.05
    f, q = extract_features(win)
    assert abs(f["hr"] - 72) < 3 and abs(f["resp_rate"] - 16) < 1.5 and abs(f["spo2"] - 97) < 1.5


def test_nothing_wired_is_reported_not_fatal():
    clk = Clock()
    sig = simulate_window(seed=5)
    st = Station(NewChipsBus(clk, sig, mpu=False, hub=False), None)
    res = st.check()
    assert res["ppg"] is False and res["imu"] is False


class LisBus:
    """A LIS3DH at 0x18 with a 32-sample stream FIFO; nothing else answers."""

    def __init__(self, clock, g=(0.0, 0.0, 1.0)):
        self.clock, self.g, self.fifo, self.n, self.on, self.over = clock, np.array(g), [], 0, False, False
        self.regs = {}

    def _gen(self):
        if not self.on:
            return
        while self.n < int(self.clock() * 50):
            self.fifo.append(np.round(self.g * 16000).astype("<i2").tobytes())
            if len(self.fifo) > 32:
                self.fifo.pop(0)
                self.over = True
            self.n += 1

    def read(self, addr, reg, n):
        if addr != 0x18:
            raise OSError(121, "no device")
        self._gen()
        if reg == 0x0F:
            return bytes([0x33])
        if reg == 0x2F:
            c = len(self.fifo)
            src = (0x20 if c == 0 else 0) | (0x40 if self.over else 0) | (min(c, 31) if c < 32 else 31)
            return bytes([src])
        if reg == (0x28 | 0x80):
            k = n // 6
            out, self.fifo = b"".join(self.fifo[:k]), self.fifo[k:]
            self.over = False
            return out
        return bytes(n)

    def write(self, addr, reg, data):
        if addr != 0x18:
            raise OSError(121, "no device")
        self.regs[reg] = data[0]
        if reg == 0x2E and data[0] == 0x80:
            self.on = True


def test_lis3dh_fifo_reads_gravity():
    from prodrome.drivers import LIS3DH
    t = [0.0]
    bus = LisBus(lambda: t[0])
    d = LIS3DH(bus)
    assert d.probe()
    d.setup()
    t[0] = 0.5
    acc = d.read()
    assert 24 <= len(acc) <= 26
    assert np.allclose(acc, [0, 0, 1.0], atol=1e-3)
    assert bus.regs[0x20] == 0x47 and bus.regs[0x23] == 0x88


def test_station_falls_back_to_lis3dh():
    from prodrome.jetson_sensors import Station
    bus = LisBus(lambda: 0.0)
    st = Station(i2c=bus)
    res = st.check()
    assert res["imu"] is True and st.describe()["imu"] == "LIS3DH"
    assert st.nominal_fs()["acc"] == 50
