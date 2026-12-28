"""Read Prodrome's sensors directly from the Raspberry Pi 3's 40-pin header (wired bedside setup).

Core set (three boards + camera):
  MAX30102/MAX30101  pulse   I2C  bus 1, addr 0x57 pins 3 SDA, 5 SCL
  TMP117 x2          temps   I2C  bus 1, addr 0x48 (core, ADD0->GND) and 0x49 (finger, ADD0->V+)
  USB webcam                 USB port (breathing + movement; see prodrome/camera.py)
Optional upgrades, used automatically when present:
  MAX30003  ECG      SPI  /dev/spidev0.0   pins 19 MOSI, 21 MISO, 23 SCLK, 24 CS0
  LSM6DSO   motion   I2C  bus 1, addr 0x6B (0x6A if SDO/SA0 -> GND), or MPU-6050 at 0x68, or LIS3DH at 0x18/0x19
  SparkFun SEN-15219 pulse (MAX32664 hub) I2C 0x55, plus RST -> pin 31, MFIO -> pin 29
The station uses whichever pulse and motion board answers.
Power from pin 1 or 17 (3.3 V), ground from pin 6/9/14/20/25.

Each sensor buffers samples in its own FIFO; we drain the FIFOs every ~100 ms, so Linux timing
jitter does not distort the signal. Every 30 s window is resampled onto the exact rates the
pipeline expects (ECG 250 Hz, PPG 100 Hz, IMU 50 Hz, temperature 1 Hz) and handed to the same
outputs as the BLE receiver (record / features / model).

  python3 -m prodrome.pi_sensors --check                      # is everything wired right?
  python3 -m prodrome.pi_sensors --sink features --sink record
  python3 -m prodrome.pi_sensors --continuous --sink model    # every 30 s instead of every 5 min

No hardware yet? This runs a simulated patient through the same steps, as if only the camera, the chest temperature board
and the motion board were connected. Add --pulse-board to include the pulse board. Open prodrome-app to watch it:
  python3 -m prodrome.pi_sensors --simulate --sink model

The recommended way to run a live bed: the Raspberry Pi only sends vital signs, and the laptop runs the SI (docs/PI_SETUP.md).
  python3 -m prodrome.pi_sensors --continuous --sink send --laptop 192.168.1.20
  python3 -m prodrome.pi_sensors --simulate --sink send --laptop 127.0.0.1 --fault no-temp:3-5 --fault no-wifi:7-9 --fault restart:10

Needs: sudo apt install python3-smbus2 python3-spidev   (turn on I2C, and SPI for the ECG chip, in raspi-config)
Python 3.6 compatible. The LIS3DH and TMP117 have run on a Raspberry Pi 3; the other chips are untested. Register values follow the datasheets and
public example code; confirm them against the datasheet of the exact breakout you buy.

SAFETY: while any sensor touches a person, power the Raspberry Pi from a USB power bank, never the
wall adapter, and never connect the Raspberry Pi to a mains-powered monitor/PC by cable at the same time.
"""
import argparse
import sys
import time

import numpy as np

WINDOW_S = 30
TARGET_FS = {"ecg": 250, "ppg_ir": 100, "ppg_red": 100, "acc": 50, "t_core": 1, "t_periph": 1}


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


from .drivers import I2C, SPI, GPIO, MAX30101, MAX32664, TMP117, LSM6DSO, MPU6050, LIS3DH, MAX30003  # noqa: F401


# ============================================================================ window recorder
class Station:
    """Owns the drivers. Collects one window by polling FIFOs, then resamples to target rates."""

    def __init__(self, i2c=None, spi=None, core_addr=0x48, periph_addr=0x49, imu_addr=0x6B, camera=None, gpio=None):
        self.camera = camera                                         # camera.CameraSource or None
        self.ppg = MAX30101(i2c) if i2c else None
        # alternatives tried when the first choice does not answer
        self.alternatives = {"ppg": [MAX32664(i2c, gpio)] if i2c else [],
                             "imu": [LSM6DSO(i2c, 0x6A if imu_addr == 0x6B else 0x6B), MPU6050(i2c), LIS3DH(i2c), LIS3DH(i2c, 0x19)] if i2c else []}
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
            res[name] = self._probe(dev)
            for alt in self.alternatives.get(name, []) if res[name] is not True else []:
                r = self._probe(alt)
                if r is True:
                    setattr(self, name, alt)
                    res[name] = True
                    break
        self.present = {k: v is True for k, v in res.items()}
        return res

    @staticmethod
    def _probe(dev):
        try:
            return bool(dev.probe())
        except OSError as e:
            # 121 Remote I/O / 6 ENXIO = nothing answered at that address: not wired or wrong address
            return False if getattr(e, "errno", None) in (121, 6, 5) else "error: %s" % e
        except Exception as e:
            return "error: %s" % e

    def nominal_fs(self):
        return {"ecg": _fs(self.ecg, MAX30003.FS), "ppg_ir": _fs(self.ppg, MAX30101.FS), "ppg_red": _fs(self.ppg, MAX30101.FS),
                "acc": _fs(self.imu, LSM6DSO.FS), "t_core": 1, "t_periph": 1}

    def describe(self):
        """Which chip is in use for each slot, e.g. {'ppg': 'MAX32664', 'imu': 'MPU6050'}."""
        return {k: type(getattr(self, k)).__name__ for k, v in self.present.items() if v and k != "camera"}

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
        win = build_window(buf, seconds, self.nominal_fs())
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


def _fs(dev, default):
    return getattr(dev, "FS", default) if dev is not None else default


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


# ============================================================================ no hardware
FAULTS = ("no-temp", "no-camera", "no-pulse", "bad-camera", "bad-pulse", "no-wifi", "restart")


def read_fault(text):
    """"no-temp:3-5" -> ("no-temp", 3.0, 5.0). "restart:10" happens once, at hour 10."""
    name, _, when = text.partition(":")
    a, _, b = when.partition("-")
    try:
        if name not in FAULTS:
            raise ValueError
        return name, float(a), float(b or a)
    except ValueError:
        raise argparse.ArgumentTypeError("use NAME:FROM-TO in hours, with NAME one of %s" % ", ".join(FAULTS))


def break_window(win, faults, rng):
    """A pulled-out sensor gives nothing; a bad signal gives noise."""
    for name in faults:
        if name == "no-temp":
            win["t_core"] = np.zeros_like(win["t_core"])
            win["missing"] = win["missing"] + ["t_core"]
        elif name == "no-camera":
            win.update(chest=None, face_rgb=None, camera_missing=True)
        elif name == "no-pulse":
            for k in ("ppg_ir", "ppg_red"):
                win[k] = np.zeros_like(win[k])
            win["missing"] = win["missing"] + ["ppg_ir", "ppg_red"]
        elif name == "bad-camera" and win.get("chest") is not None:
            for k in ("chest", "face_rgb"):
                win[k] = rng.normal(0, 1, np.shape(win[k])) * (np.std(win[k]) + 1e-9) + np.mean(win[k])
        elif name == "bad-pulse":
            for k in ("ppg_ir", "ppg_red"):
                win[k] = rng.normal(0, 1, np.shape(win[k])) * (np.std(win[k]) + 1e-9) + np.mean(win[k])


def run_simulated(sinks, hours=16.0, speed=600.0, pulse_board=False, septic=True, seed=7, sleep=time.sleep, faults=()):
    """One simulated patient through the wired setup: the same windows the boards would give, one per 5 minutes."""
    from .config import BASE_FEATURES, EPOCH_MIN
    from .outputs import send
    from .simulate import fill_gaps, simulate_cohort, simulate_window
    c = simulate_cohort(1, max(16, int(np.ceil(hours))), seed=seed, overrides={"septic": septic})
    X = c.X[0].copy()
    fill_gaps(X)
    n = min(len(X), int(hours * 60 / EPOCH_MIN))
    log("simulated patient, not real readings: %d windows, %s" % (
        n, "sepsis at %.1f h" % (c.onset[0] * EPOCH_MIN / 60.0) if c.onset[0] >= 0 else "stays well"))
    began = 0
    missing = ["ecg", "t_periph"] + ([] if pulse_board else ["ppg_ir", "ppg_red"])
    for t in range(n):
        v = dict(zip(BASE_FEATURES, X[t]))
        win = simulate_window(hr=v["hr"], rmssd=max(v["rmssd"], 3), sdnn=max(v["sdnn"], 4),
                              resp_rate=float(np.clip(v["resp_rate"], 7, 40)), perf_index=max(v["perf_index"], 0.2),
                              spo2=v["spo2"], pulse_amp_var=v["pulse_amp_var"], t_core=v["t_core"], t_periph=v["t_periph"],
                              motion=float(np.clip(v["activity"], 0, 1)), skin_tone=int(c.demo["skin_tone"][0]), seed=seed * 10000 + t)
        win.pop("truth")
        for k in missing:
            win[k] = np.zeros_like(win[k])
        win.update(missing=list(missing), camera_missing=False, lost_packets=0, status=None, received_at=time.time(), closed_by="simulated")
        hour, wide = t * EPOCH_MIN / 60.0, EPOCH_MIN / 60.0
        now = [f for f, a, b in faults if a <= hour < (a + wide - 1e-9 if f == "restart" else b)]
        break_window(win, now, np.random.default_rng(seed * 10000 + t))
        if "restart" in now:
            began = t                                       # a Raspberry Pi that restarts counts its time from zero again
            log("simulated: the Raspberry Pi restarts at %.1f h" % hour)
        win["clock_s"] = (t - began) * EPOCH_MIN * 60.0
        for s in sinks:
            if hasattr(s, "offline"):
                s.offline = "no-wifi" in now
                if "restart" in now:
                    s.restart()
        send(sinks, win)
        if t < n - 1:
            sleep(EPOCH_MIN * 60 / speed)


# ============================================================================ CLI
def main(argv=None):
    from .config import recordings_dir
    from .outputs import build_outputs, send
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="probe each sensor and exit")
    ap.add_argument("--sink", action="append", choices=["record", "features", "model", "send"])
    ap.add_argument("--laptop", help="--sink send: the laptop's address, or address:port")
    ap.add_argument("--pair", help="--sink send: file with the pairing code (default ~/.prodrome-pair)")
    ap.add_argument("--outdir", default=recordings_dir(), help="default: %(default)s")
    ap.add_argument("--bed", help="name of an extra live bed, e.g. 2; leave out for the usual one")
    ap.add_argument("--results", default="results")
    ap.add_argument("--continuous", action="store_true", help="a window every 30 s instead of every 5 min")
    ap.add_argument("--windows", type=int, default=0, help="stop after this many windows (0 = run forever)")
    ap.add_argument("--i2c-bus", type=int, default=1)
    ap.add_argument("--spi", default="0.0", help="SPI bus.device, or 'none' if no ECG is attached")
    ap.add_argument("--imu-addr", type=lambda s: int(s, 0), default=0x6B)
    ap.add_argument("--camera", default="usb0", help="'usbN' for USB webcam N, 'csi' for a Raspberry Pi camera, or 'none'")
    ap.add_argument("--skin-tone", type=int, choices=range(1, 7), help="Fitzpatrick type of the person (for fair uncertainty)")
    ap.add_argument("--simulate", action="store_true", help="no hardware: a simulated patient (marked as simulated)")
    ap.add_argument("--pulse-board", action="store_true", help="--simulate: include the pulse board")
    ap.add_argument("--well", action="store_true", help="--simulate: the patient stays well")
    ap.add_argument("--hours", type=float, default=16.0, help="--simulate: hours to play (default: %(default)s)")
    ap.add_argument("--speed", type=float, default=600.0, help="--simulate: times faster than real life (default: %(default)s)")
    ap.add_argument("--fault", action="append", type=read_fault, default=[], metavar="NAME:FROM-TO",
                    help="--simulate: something goes wrong between these hours. NAME: " + ", ".join(FAULTS))
    a = ap.parse_args(argv)
    if a.bed and "send" in (a.sink or []):
        ap.error("--bed is for --sink model. A bed that sends to the laptop is always the usual live bed")
    laptop = None
    if a.laptop:
        from .link import PORT
        host, _, port = a.laptop.partition(":")
        laptop = (host, int(port or PORT))

    if a.simulate:
        fitted = ["camera", "t_core", "imu"] + (["ppg"] if a.pulse_board else [])
        try:
            run_simulated(build_outputs(a.sink, a.outdir, a.results, simulated=True, sensors=fitted, laptop=laptop, pair=a.pair, bed=a.bed),
                          hours=a.hours, speed=a.speed, pulse_board=a.pulse_board, septic=not a.well, faults=a.fault)
        except KeyboardInterrupt:
            log("stopped")
        return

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
            log("SPI %s not available (%s). Only the optional ECG chip needs it: turn SPI on in raspi-config, or add --spi none." % (a.spi, e))

    cam = None
    if a.camera != "none":
        try:
            from .camera import CameraSource
            cam = CameraSource(usb=int(a.camera[3:]) if a.camera.startswith("usb") else None)
        except Exception as e:
            log("camera not available (%s): breathing will come from the pulse sensor" % e)
    gpio = None
    try:
        gpio = GPIO()
    except Exception as e:
        log("RPi.GPIO not available (%s): the SEN-15219 pulse board's reset pin won't be driven" % e)
    st = Station(i2c, spi, imu_addr=a.imu_addr, camera=cam, gpio=gpio)
    res = st.check()
    for k, v in res.items():
        log("%-9s %s" % (k, ("OK (%s)" % st.describe().get(k, k)) if v is True else "NOT FOUND" if v is False else v))
    from .bedside import SOURCES, PLAIN, not_fitted
    connected = [k for k, v in st.present.items() if v]
    none = not_fitted({"sensors": connected}) if connected else list(SOURCES)
    names = {p[0]: p[1].lower() for p in PLAIN}
    log("can measure: %s" % (", ".join(names[f] for f in SOURCES if f not in none) or "nothing yet"))
    if none:
        log("no sensor for: %s (fine if you haven't bought one; otherwise check its wires and start again)" % ", ".join(names[f] for f in none))
    if a.check:
        return
    if not any(st.present.values()):
        sys.exit("No sensors found. Run with --check and see docs/PI_SETUP.md.")
    st.setup()

    period = WINDOW_S if a.continuous else 300
    sinks = build_outputs(a.sink, a.outdir, a.results,
                          patient={"skin_tone": a.skin_tone} if a.skin_tone else None, period_s=period, sensors=connected, laptop=laptop, pair=a.pair, bed=a.bed)
    n = 0
    try:
        while not a.windows or n < a.windows:
            start = time.monotonic()
            win = st.record_window()
            send(sinks, win)
            n += 1
            rest = period - (time.monotonic() - start)
            if rest > 0 and (not a.windows or n < a.windows):
                time.sleep(rest)
    except KeyboardInterrupt:
        log("stopped after %d windows" % n)


if __name__ == "__main__":
    main()
