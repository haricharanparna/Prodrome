"""Read Prodrome's sensors directly from the Jetson Nano's 40-pin header (wired bedside setup).

Core set (three boards + camera):
  MAX30102/MAX30101  pulse   I2C  bus 1, addr 0x57 pins 3 SDA, 5 SCL
  TMP117 x2          temps   I2C  bus 1, addr 0x48 (core, ADD0->GND) and 0x49 (finger, ADD0->V+)
  Raspberry Pi HQ camera     CSI ribbon (breathing + movement; see prodrome/camera.py)
Optional upgrades, used automatically when present:
  MAX30003  ECG      SPI  /dev/spidev0.0   pins 19 MOSI, 21 MISO, 23 SCLK, 24 CS0
  LSM6DSO   motion   I2C  bus 1, addr 0x6B (0x6A if SDO/SA0 -> GND)
Power from pin 1 or 17 (3.3 V), ground from pin 6/9/14/20/25.

Each sensor buffers samples in its own FIFO; we drain the FIFOs every ~100 ms, so Linux timing
jitter does not distort the signal. Every 30 s window is resampled onto the exact rates the
pipeline expects (ECG 250 Hz, PPG 100 Hz, IMU 50 Hz, temperature 1 Hz) and handed to the same
outputs as the BLE receiver (record / features / model).

  python3 -m prodrome.jetson_sensors --check                      # is everything wired right?
  python3 -m prodrome.jetson_sensors --sink features --sink record
  python3 -m prodrome.jetson_sensors --continuous --sink model    # every 30 s instead of every 5 min

Needs: pip3 install smbus2 spidev   (enable SPI first: sudo /opt/nvidia/jetson-io/jetson-io.py)
Python 3.6 compatible. NOT YET TESTED ON REAL CHIPS: register values follow the datasheets and
public example code; confirm them against the datasheet of the exact breakout you buy.

SAFETY: while any sensor touches a person, power the Jetson from a USB-C power bank, never the
wall adapter, and never connect the Jetson to a mains-powered monitor/PC by cable at the same time.
"""
import argparse
import os
import sys
import time

import numpy as np

WINDOW_S = 30
TARGET_FS = {"ecg": 250, "ppg_ir": 100, "ppg_red": 100, "acc": 50, "t_core": 1, "t_periph": 1}


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


# ============================================================================ buses
class I2C:
    """Thin wrapper over smbus2 so drivers can be tested with a fake bus."""

    def __init__(self, bus=1):
        from smbus2 import SMBus
        self.bus = SMBus(bus)

    def read(self, addr, reg, n):
        return bytes(self.bus.read_i2c_block_data(addr, reg, n))

    def write(self, addr, reg, data):
        self.bus.write_i2c_block_data(addr, reg, list(data))


class SPI:
    def __init__(self, bus=0, dev=0, hz=1000000):
        import spidev
        self.spi = spidev.SpiDev()
        self.spi.open(bus, dev)
        self.spi.max_speed_hz = hz
        self.spi.mode = 0

    def xfer(self, data):
        return bytes(self.spi.xfer2(list(data)))


# ============================================================================ drivers
class MAX30101:
    """PPG in SpO2 mode: red + IR at 100 samples/s, 18-bit, raw counts including DC."""
    ADDR, PART_ID = 0x57, 0x15
    R_INT1, R_WR, R_OVF, R_RD, R_DATA, R_FIFO_CFG, R_MODE, R_SPO2, R_LED1, R_LED2, R_ID = (
        0x00, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0C, 0x0D, 0xFF)
    FS = 100

    def __init__(self, i2c, addr=ADDR, led_ma=7.0):
        self.i2c, self.addr, self.led = i2c, addr, led_ma
        self.overflows = 0

    def probe(self):
        return self.i2c.read(self.addr, self.R_ID, 1)[0] == self.PART_ID

    def setup(self):
        w = lambda r, v: self.i2c.write(self.addr, r, [v])
        w(self.R_MODE, 0x40)                       # reset
        time.sleep(0.05)
        w(self.R_FIFO_CFG, 0x10)                   # no averaging, FIFO rollover on
        w(self.R_SPO2, (0b01 << 5) | (0b001 << 2) | 0b11)   # 4096 nA range, 100 sps, 411 us = 18 bit
        pa = int(min(255, max(0, self.led / 0.2)))           # 0.2 mA per step
        w(self.R_LED1, pa)                         # red
        w(self.R_LED2, pa)                         # IR
        for r in (self.R_WR, self.R_OVF, self.R_RD):
            w(r, 0)
        w(self.R_MODE, 0x03)                       # SpO2 mode: red + IR

    def read(self):
        """-> (red counts, ir counts) arrays of the samples waiting in the FIFO."""
        wr, ovf, rd = (self.i2c.read(self.addr, r, 1)[0] for r in (self.R_WR, self.R_OVF, self.R_RD))
        if ovf:
            self.overflows += ovf
        n = 32 if ovf else (wr - rd) & 0x1F
        if n == 0:
            return np.zeros(0), np.zeros(0)
        raw = b"".join(self.i2c.read(self.addr, self.R_DATA, 6) for _ in range(n))   # 6 bytes/sample
        a = np.frombuffer(raw, np.uint8).reshape(n, 2, 3).astype(np.int64)
        v = ((a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]) & 0x3FFFF
        return v[:, 0].astype(float), v[:, 1].astype(float)


class TMP117:
    """Temperature, +/-0.1 C class. Continuous conversion, read the latest value."""
    ID = 0x0117

    def __init__(self, i2c, addr):
        self.i2c, self.addr = i2c, addr

    def probe(self):
        b = self.i2c.read(self.addr, 0x0F, 2)
        return ((b[0] << 8) | b[1]) & 0x0FFF == self.ID

    def setup(self):
        pass                                        # power-on default: continuous conversion

    def read(self):
        b = self.i2c.read(self.addr, 0x00, 2)
        raw = (b[0] << 8) | b[1]
        if raw & 0x8000:
            raw -= 1 << 16
        return raw * 0.0078125


class LSM6DSO:
    """Accelerometer at 52 Hz, +/-2 g, drained from the 3 kB FIFO."""
    WHO = 0x6C
    R_WHO, R_CTRL1, R_CTRL3, R_FIFO3, R_FIFO4, R_ST1, R_ST2, R_OUT = 0x0F, 0x10, 0x12, 0x09, 0x0A, 0x3A, 0x3B, 0x78
    FS = 52
    G_PER_LSB = 0.061e-3

    def __init__(self, i2c, addr=0x6B):
        self.i2c, self.addr = i2c, addr

    def probe(self):
        return self.i2c.read(self.addr, self.R_WHO, 1)[0] == self.WHO

    def setup(self):
        w = lambda r, v: self.i2c.write(self.addr, r, [v])
        w(self.R_CTRL3, 0x01)                       # software reset
        time.sleep(0.05)
        w(self.R_CTRL3, 0x44)                       # block data update + auto-increment
        w(self.R_CTRL1, 0x30)                       # accel 52 Hz, +/-2 g
        w(self.R_FIFO3, 0x03)                       # batch accel at 52 Hz into FIFO
        w(self.R_FIFO4, 0x06)                       # FIFO continuous mode

    def read(self):
        """-> (n, 3) accelerations in g."""
        s = self.i2c.read(self.addr, self.R_ST1, 2)
        n = s[0] | ((s[1] & 0x03) << 8)
        out = []
        for _ in range(n):
            b = self.i2c.read(self.addr, self.R_OUT, 7)              # tag + X, Y, Z
            if (b[0] >> 3) != 0x02:                                  # 0x02 = accelerometer sample
                continue
            out.append(np.frombuffer(b[1:7], "<i2").astype(float) * self.G_PER_LSB)
        return np.array(out).reshape(-1, 3)


class MAX30003:
    """Single-lead ECG over SPI at 256 samples/s (resampled to 250 Hz later).
    Needs a 32.768 kHz clock on FCLK: use a breakout that has one on board."""
    R_STATUS, R_SW_RST, R_SYNCH, R_FIFO_RST, R_INFO = 0x01, 0x08, 0x09, 0x0A, 0x0F
    R_GEN, R_CAL, R_EMUX, R_ECG, R_FIFO = 0x10, 0x12, 0x14, 0x15, 0x21
    FS = 256
    # Configuration words from the datasheet / ProtoCentral's open-source example, with the
    # ECG rate set to 256 sps. Verify against the MAX30003 datasheet for your board.
    CONFIG = [(R_GEN, 0x081007), (R_CAL, 0x720000), (R_EMUX, 0x0B0000), (R_ECG, 0x405000)]

    def __init__(self, spi):
        self.spi = spi
        self.overflows = 0

    def _w(self, reg, val):
        self.spi.xfer([(reg << 1) & 0xFE, (val >> 16) & 0xFF, (val >> 8) & 0xFF, val & 0xFF])

    def _r(self, reg):
        b = self.spi.xfer([(reg << 1) | 1, 0, 0, 0])
        return (b[1] << 16) | (b[2] << 8) | b[3]

    def probe(self):
        return (self._r(self.R_INFO) >> 20) & 0xF == 0x5          # INFO register revision nibble

    def setup(self):
        self._w(self.R_SW_RST, 0)
        time.sleep(0.1)
        for reg, val in self.CONFIG:
            self._w(reg, val)
        self._w(self.R_SYNCH, 0)

    def read(self):
        """Drain the ECG FIFO -> array of 18-bit signed samples."""
        out = []
        for _ in range(64):                                          # FIFO holds 32; stop at empty
            word = self._r(self.R_FIFO)
            etag = (word >> 3) & 0x7
            if etag == 0x6:                                          # empty
                break
            if etag == 0x7:                                          # overflow: data lost, restart FIFO
                self.overflows += 1
                self._w(self.R_FIFO_RST, 0)
                break
            v = word >> 6
            if v & 0x20000:
                v -= 1 << 18
            out.append(float(v))
            if etag in (0x2, 0x3):                                   # last valid sample
                break
        return np.array(out)


# ============================================================================ window recorder
class Station:
    """Owns the drivers. Collects one window by polling FIFOs, then resamples to target rates."""

    def __init__(self, i2c=None, spi=None, core_addr=0x48, periph_addr=0x49, imu_addr=0x6B, camera=None):
        self.camera = camera                                         # camera.CameraSource or None
        self.ppg = MAX30101(i2c) if i2c else None
        self.t_core = TMP117(i2c, core_addr) if i2c else None
        self.t_periph = TMP117(i2c, periph_addr) if i2c else None
        self.imu = LSM6DSO(i2c, imu_addr) if i2c else None
        self.ecg = MAX30003(spi) if spi else None
        self.present = {}

    def check(self):
        """Probe each chip; returns {name: True/False/'error ...'}."""
        res = {}
        if self.camera is not None:
            try:
                res["camera"] = bool(self.camera.ok())
            except Exception as e:
                res["camera"] = "error: %s" % e
        for name in ("ecg", "ppg", "t_core", "t_periph", "imu"):
            dev = getattr(self, name)
            if dev is None:
                res[name] = "bus not available"
                continue
            try:
                res[name] = bool(dev.probe())
            except OSError as e:
                # 121 Remote I/O / 6 ENXIO = nothing answered at that address: not wired or wrong address
                res[name] = False if getattr(e, "errno", None) in (121, 6, 5) else "error: %s" % e
            except Exception as e:
                res[name] = "error: %s" % e
        self.present = {k: v is True for k, v in res.items()}
        return res

    def setup(self):
        for name, ok in self.present.items():
            if ok and name != "camera":
                getattr(self, name).setup()

    def record_window(self, seconds=WINDOW_S, poll_s=0.1, clock=time.monotonic, sleep=time.sleep):
        """Poll all FIFOs for `seconds`; return a pipeline window dict (same as protocol.packets_to_window)."""
        buf = {"ecg": [], "ppg_red": [], "ppg_ir": [], "acc": [], "t_core": [], "t_periph": []}
        t0 = clock()
        next_temp = t0
        for dev in ("ppg", "imu", "ecg"):                            # discard stale samples
            if self.present.get(dev):
                getattr(self, dev).read()
        cam_on = bool(self.present.get("camera"))
        if cam_on:
            self.camera.start()
        while clock() - t0 < seconds:
            now = clock() - t0
            try:
                if self.present.get("ecg"):
                    buf["ecg"].append(self.ecg.read())
                if self.present.get("ppg"):
                    red, ir = self.ppg.read()
                    buf["ppg_red"].append(red)
                    buf["ppg_ir"].append(ir)
                if self.present.get("imu"):
                    buf["acc"].append(self.imu.read())
                if clock() >= next_temp:
                    for k in ("t_core", "t_periph"):
                        if self.present.get(k):
                            buf[k].append(np.array([getattr(self, k).read()]))
                    next_temp += 1.0
            except OSError as e:                                     # loose wire / bus glitch: keep going
                log("bus error at %.1f s: %s" % (now, e))
            sleep(poll_s)
        # final drain: samples still sitting in the FIFOs belong to this window
        if self.present.get("ecg"):
            buf["ecg"].append(self.ecg.read())
        if self.present.get("ppg"):
            red, ir = self.ppg.read()
            buf["ppg_red"].append(red)
            buf["ppg_ir"].append(ir)
        if self.present.get("imu"):
            buf["acc"].append(self.imu.read())
        win = build_window(buf, seconds)
        win.update(self.camera.stop(seconds) if cam_on else {"chest": None, "camera_missing": True})
        return win


def _resample(x, n_target):
    """Spread the samples a FIFO produced evenly over the window, then resample to n_target.
    Valid because each chip samples on its own steady clock; only the read-out time jitters."""
    x = np.asarray(x, float)
    if len(x) < 2:
        return None
    src = np.linspace(0, 1, len(x), endpoint=False)
    dst = np.linspace(0, 1, n_target, endpoint=False)
    if x.ndim == 1:
        return np.interp(dst, src, x)
    return np.stack([np.interp(dst, src, x[:, k]) for k in range(x.shape[1])], -1)


def build_window(buf, seconds=WINDOW_S, nominal_fs=None):
    """Raw per-sensor sample lists -> window dict the pipeline understands. A sensor that produced
    far fewer samples than its rate implies (FIFO overflow, unplugged) is flagged via channel_loss."""
    nominal_fs = nominal_fs or {"ecg": MAX30003.FS, "ppg_ir": MAX30101.FS, "ppg_red": MAX30101.FS,
                                "acc": LSM6DSO.FS, "t_core": 1, "t_periph": 1}
    win, loss, missing = {}, {}, []
    for k in ("ecg", "ppg_ir", "ppg_red", "acc", "t_core", "t_periph"):
        parts = [p for p in buf.get(k, []) if len(p)]
        x = np.concatenate(parts) if parts else np.zeros(0)
        n_target = TARGET_FS[k] * WINDOW_S
        expected = nominal_fs[k] * seconds
        got = len(x)
        r = _resample(x, n_target)
        names = ["acc_x", "acc_y", "acc_z"] if k == "acc" else [k]
        if r is None:
            missing += names
            r = np.zeros((n_target, 3)) if k == "acc" else np.zeros(n_target)
        lf = float(np.clip(1 - got / expected, 0, 1)) if expected else 0.0
        for nm in names:
            loss[nm] = 1.0 if nm in missing else lf
        win[k] = r
    win.update(lost_packets=0, channel_loss=loss, missing=missing, status=None,
               received_at=time.time(), closed_by="wired")
    return win


# ============================================================================ CLI
def main(argv=None):
    from .receiver import RecordSink, FeatureSink, ModelSink
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="probe each sensor and exit")
    ap.add_argument("--sink", action="append", choices=["record", "features", "model"])
    ap.add_argument("--outdir", default="recordings")
    ap.add_argument("--results", default="results")
    ap.add_argument("--continuous", action="store_true", help="a window every 30 s instead of every 5 min")
    ap.add_argument("--windows", type=int, default=0, help="stop after this many windows (0 = run forever)")
    ap.add_argument("--i2c-bus", type=int, default=1)
    ap.add_argument("--spi", default="0.0", help="SPI bus.device, or 'none' if no ECG is attached")
    ap.add_argument("--imu-addr", type=lambda s: int(s, 0), default=0x6B)
    ap.add_argument("--camera", default="csi", help="'csi' (HQ camera), 'usbN' for USB webcam N, or 'none'")
    a = ap.parse_args(argv)

    try:
        i2c = I2C(a.i2c_bus)
    except Exception as e:
        log("I2C bus %d not available (%s). Is smbus2 installed?" % (a.i2c_bus, e))
        i2c = None
    spi = None
    if a.spi != "none":
        try:
            b, d = (int(v) for v in a.spi.split("."))
            spi = SPI(b, d)
        except Exception as e:
            log("SPI %s not available (%s). Enable SPI with jetson-io.py and pip3 install spidev." % (a.spi, e))

    cam = None
    if a.camera != "none":
        try:
            from .camera import CameraSource
            cam = CameraSource(usb=int(a.camera[3:]) if a.camera.startswith("usb") else None)
        except Exception as e:
            log("camera not available (%s): breathing will come from the pulse sensor" % e)
    st = Station(i2c, spi, imu_addr=a.imu_addr, camera=cam)
    res = st.check()
    for k, v in res.items():
        log("%-9s %s" % (k, "OK" if v is True else "NOT FOUND" if v is False else v))
    if a.check:
        return
    if not any(st.present.values()):
        sys.exit("No sensors found. Run with --check and see JETSON_SETUP.md.")
    st.setup()

    chosen = a.sink or ["features"]
    if "record" in chosen or "model" in chosen:
        os.makedirs(a.outdir, exist_ok=True)
    sinks = []
    for s in chosen:
        if s == "record":
            sinks.append(RecordSink(a.outdir))
        elif s == "features":
            sinks.append(FeatureSink(os.path.join(a.outdir, "features.jsonl") if "record" in chosen else None))
        else:
            sinks.append(ModelSink(a.results, os.path.join(a.outdir, "gateway.jsonl")))

    period = WINDOW_S if a.continuous else 300
    n = 0
    try:
        while not a.windows or n < a.windows:
            start = time.monotonic()
            win = st.record_window()
            for s in sinks:
                try:
                    s(win)
                except Exception as e:
                    log("output %s failed: %s: %s" % (type(s).__name__, type(e).__name__, e))
            n += 1
            rest = period - (time.monotonic() - start)
            if rest > 0 and (not a.windows or n < a.windows):
                time.sleep(rest)
    except KeyboardInterrupt:
        log("stopped after %d windows" % n)


if __name__ == "__main__":
    main()
