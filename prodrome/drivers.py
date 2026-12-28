"""Register-level drivers for the sensor boards on the Raspberry Pi's 40-pin header.

  MAX30101 / MAX30102  pulse (PPG), I2C 0x57      TMP117   temperature, I2C 0x48 / 0x49
  LSM6DSO              accelerometer, I2C 0x6B    MAX30003 ECG, SPI
  MPU-6050             accelerometer, I2C 0x68    MAX32664 hub (SparkFun SEN-15219), I2C 0x55
Each driver: probe() -> is the chip there?, setup(), read() -> samples waiting in its FIFO.
Register values follow the datasheets and public example code: confirm them for your exact board.
Python 3.6 compatible. The LIS3DH and TMP117 have run on a Raspberry Pi 3; the other chips are untested.
"""
import time

import numpy as np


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

    def write_raw(self, addr, data):
        from smbus2 import i2c_msg
        self.bus.i2c_rdwr(i2c_msg.write(addr, list(data)))

    def read_raw(self, addr, n):
        from smbus2 import i2c_msg
        m = i2c_msg.read(addr, n)
        self.bus.i2c_rdwr(m)
        return bytes(list(m))


class GPIO:
    """Two output pins on the Raspberry Pi header (BOARD numbering), via RPi.GPIO."""

    def __init__(self):
        import RPi.GPIO as G
        self.G = G
        G.setwarnings(False)
        G.setmode(G.BOARD)
        self.ready = set()

    def out(self, pin, value):
        if pin not in self.ready:
            self.G.setup(pin, self.G.OUT)
            self.ready.add(pin)
        self.G.output(pin, self.G.HIGH if value else self.G.LOW)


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


class MPU6050:
    """Accelerometer at 50 Hz, +/-2 g, drained from the 1 kB FIFO (Adafruit STEMMA QT board, 0x68)."""
    WHO = 0x68
    R_SMPLRT, R_CONFIG, R_ACCEL_CFG, R_FIFO_EN, R_INT_STATUS = 0x19, 0x1A, 0x1C, 0x23, 0x3A
    R_USER_CTRL, R_PWR1, R_FIFO_CNT, R_FIFO, R_WHO = 0x6A, 0x6B, 0x72, 0x74, 0x75
    FS = 50
    G_PER_LSB = 1.0 / 16384

    def __init__(self, i2c, addr=0x68):
        self.i2c, self.addr = i2c, addr
        self.overflows = 0

    def probe(self):
        return self.i2c.read(self.addr, self.R_WHO, 1)[0] in (0x68, 0x70, 0x72)   # MPU-6050 and close clones

    def setup(self):
        w = lambda r, v: self.i2c.write(self.addr, r, [v])
        w(self.R_PWR1, 0x80)                        # reset
        time.sleep(0.1)
        w(self.R_PWR1, 0x01)                        # wake, gyro PLL clock
        w(self.R_CONFIG, 0x03)                      # 44 Hz low-pass -> 1 kHz internal rate
        w(self.R_SMPLRT, 19)                        # 1000 / (1 + 19) = 50 Hz
        w(self.R_ACCEL_CFG, 0x00)                   # +/-2 g
        w(self.R_USER_CTRL, 0x04)                   # reset FIFO
        w(self.R_USER_CTRL, 0x40)                   # enable FIFO
        w(self.R_FIFO_EN, 0x08)                     # accelerometer into FIFO

    def read(self):
        """-> (n, 3) accelerations in g."""
        if self.i2c.read(self.addr, self.R_INT_STATUS, 1)[0] & 0x10:       # FIFO overflowed: data lost
            self.overflows += 1
            self.i2c.write(self.addr, self.R_USER_CTRL, [0x44])            # reset + keep enabled
            return np.zeros((0, 3))
        c = self.i2c.read(self.addr, self.R_FIFO_CNT, 2)
        n = ((c[0] << 8) | c[1]) // 6
        raw = b""
        for k in range(0, n * 6, 30):                                       # SMBus blocks of <= 32 bytes
            raw += self.i2c.read(self.addr, self.R_FIFO, min(30, n * 6 - k))
        return np.frombuffer(raw[:n * 6], ">i2").reshape(-1, 3).astype(float) * self.G_PER_LSB


class LIS3DH:
    """Adafruit LIS3DH breakout (accelerometer only, no gyro), I2C 0x18 (0x19 if SDO -> 3V).

    50 Hz, +/-2 g, high-resolution 12-bit mode, samples buffered in the 32-deep FIFO (stream mode).
    32 samples at 50 Hz is 0.64 s, so it must be read at least that often (the recorder polls every 0.1 s).
    Wiring: VIN -> 3.3 V, GND, SDA, SCL (solder the header pins). Run on a Raspberry Pi 3.
    """
    WHO = 0x33
    R_WHO, R_CTRL1, R_CTRL4, R_CTRL5, R_OUT, R_FIFO_CTRL, R_FIFO_SRC = 0x0F, 0x20, 0x23, 0x24, 0x28, 0x2E, 0x2F
    AUTO_INC = 0x80                                    # set the address MSB to read several registers in one go
    FS = 50
    G_PER_LSB = 1.0 / 16000                            # 1 mg per 12-bit step, data left-justified in 16 bits

    def __init__(self, i2c, addr=0x18):
        self.i2c, self.addr = i2c, addr
        self.overflows = 0

    def probe(self):
        return self.i2c.read(self.addr, self.R_WHO, 1)[0] == self.WHO

    def setup(self):
        w = lambda r, v: self.i2c.write(self.addr, r, [v])
        w(self.R_CTRL1, 0x47)                          # 50 Hz, normal power, X/Y/Z on
        w(self.R_CTRL4, 0x88)                          # block data update, +/-2 g, high resolution
        w(self.R_CTRL5, 0x40)                          # FIFO on
        w(self.R_FIFO_CTRL, 0x00)                      # bypass mode clears the FIFO ...
        w(self.R_FIFO_CTRL, 0x80)                      # ... then stream mode

    def read(self):
        """-> (n, 3) accelerations in g."""
        src = self.i2c.read(self.addr, self.R_FIFO_SRC, 1)[0]
        if src & 0x40:                                 # overrun: oldest samples were overwritten
            self.overflows += 1
        n = 0 if src & 0x20 else (src & 0x1F) + (1 if src & 0x40 else 0)
        raw = b""
        for k in range(0, n, 5):                       # 5 samples = 30 bytes per SMBus block
            raw += self.i2c.read(self.addr, self.R_OUT | self.AUTO_INC, 6 * min(5, n - k))
        return np.frombuffer(raw[:n * 6], "<i2").reshape(-1, 3).astype(float) * self.G_PER_LSB


class MAX32664:
    """SparkFun SEN-15219: a MAX32664 'biometric hub' at 0x55 in front of a MAX30101.

    The hub is driven by commands (family, index, data), not registers. We run it in
    'sensor + algorithm' mode, so every sample carries the raw IR and red counts (what Prodrome's
    own pipeline uses) plus Maxim's heart rate and SpO2 (kept for comparison only).
    Wiring: Qwiic for 3.3 V/GND/SDA/SCL, plus RST -> Raspberry Pi pin 31 and MFIO -> pin 29 (defaults).
    Command codes follow Maxim's MAX32664 user guide and SparkFun's open-source library.
    NOT YET TESTED ON THE REAL BOARD.
    """
    ADDR, FS = 0x55, 100
    SAMPLE_BYTES = 18                                   # 12 sensor (IR, red, LED3, LED4) + 6 algorithm
    CMD_DELAY, ENABLE_DELAY = 0.006, 0.045

    def __init__(self, i2c, gpio=None, rst_pin=31, mfio_pin=29, addr=ADDR, sleep=time.sleep):
        self.i2c, self.gpio, self.rst, self.mfio, self.addr, self.sleep = i2c, gpio, rst_pin, mfio_pin, addr, sleep
        self.hr = self.spo2 = self.confidence = None     # Maxim's own estimates (latest sample)

    def _cmd(self, family, index, data=(), nread=1, delay=None):
        self.i2c.write_raw(self.addr, [family, index] + list(data))
        self.sleep(self.CMD_DELAY if delay is None else delay)
        b = self.i2c.read_raw(self.addr, nread)
        if b[0] != 0x00:
            raise IOError("MAX32664 command %02x %02x failed with status %d" % (family, index, b[0]))
        return b[1:]

    def reset_to_app(self):
        """RST low with MFIO high, then release: the hub boots its application (about 1 s)."""
        if self.gpio is None:
            return
        self.gpio.out(self.mfio, 1)
        self.gpio.out(self.rst, 0)
        self.sleep(0.01)
        self.gpio.out(self.rst, 1)
        self.sleep(1.0)

    def probe(self):
        self.reset_to_app()
        return self._cmd(0x02, 0x00, nread=2)[0] == 0x00          # device mode 0 = application running

    def setup(self):
        self._cmd(0x10, 0x00, [0x03])                               # output: sensor + algorithm data
        self._cmd(0x10, 0x01, [0x01])                               # FIFO interrupt threshold: 1 sample
        self._cmd(0x52, 0x00, [0x01], delay=self.ENABLE_DELAY)      # automatic gain control on
        self._cmd(0x44, 0x03, [0x01], delay=self.ENABLE_DELAY)      # MAX30101 sensor on
        self._cmd(0x52, 0x02, [0x01], delay=self.ENABLE_DELAY)      # heart rate / SpO2 algorithm, mode 1
        self.sleep(1.0)

    def read(self):
        """-> (red counts, ir counts) for the samples waiting in the hub's FIFO."""
        n = self._cmd(0x12, 0x00, nread=2)[0]
        if n == 0:
            return np.zeros(0), np.zeros(0)
        n = min(n, 32)
        b = np.frombuffer(self._cmd(0x12, 0x01, nread=1 + n * self.SAMPLE_BYTES), np.uint8)
        a = b[:n * self.SAMPLE_BYTES].reshape(n, self.SAMPLE_BYTES).astype(np.int64)
        u24 = lambda i: (a[:, i] << 16) | (a[:, i + 1] << 8) | a[:, i + 2]
        ir, red = u24(0), u24(3)
        last = a[-1]
        self.hr, self.confidence = ((last[12] << 8) | last[13]) / 10.0, int(last[14])
        self.spo2 = ((last[15] << 8) | last[16]) / 10.0
        return red.astype(float), ir.astype(float)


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
