"""Register-level drivers for the sensor boards on the Jetson's 40-pin header.

  MAX30101 / MAX30102  pulse (PPG), I2C 0x57      TMP117   temperature, I2C 0x48 / 0x49
  LSM6DSO              accelerometer, I2C 0x6B    MAX30003 ECG, SPI
Each driver: probe() -> is the chip there?, setup(), read() -> samples waiting in its FIFO.
Register values follow the datasheets and public example code: confirm them for your exact board.
Python 3.6 compatible. NOT YET TESTED ON REAL CHIPS.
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
