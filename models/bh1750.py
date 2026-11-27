"""BH1750 behaviour (ROHM BH1750FVI rev. D).

Instructions: 00h power down, 01h power on, 03h reset of the data register (only while powered), 10h/11h/13h
continuous and 20h/21h/23h one-time measurement in the high-resolution, high-resolution 2 and low-resolution
modes, 40h..7Fh change of the measurement time (MTreg, kept and applied). A read returns two bytes, high byte
first: count = lux * 1.2 * MTreg / 69 (resolution mode 2 doubles it into the 0.5 lx range), clipped to 65535, 0
while powered down or after a reset. The measurement time (120 ms, 180 ms at most) is NOT modelled: the first read
after a start already shows the input. A one-time measurement powers the chip down after its read.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Bh1750(RegisterDevice):
    def on_reset(self):
        self.on = False
        self.mode = None            # None, or (continuous, resolution 2 flag)
        self.mtreg = 69
        self.cleared = True
        self._ri = 0
        self._cur = 0

    def i2c_write(self, data: bytes):
        if not data:
            return
        op = data[0]
        self._ri = 0
        if op == 0x00:
            self.on, self.mode = False, None
        elif op == 0x01:
            self.on = True
        elif op == 0x07 or op == 0x03:
            if self.on:
                self.cleared = True
        elif op & 0xE0 == 0x40:
            self.mtreg = self.mtreg & 0x1F | (op & 7) << 5
        elif op & 0xE0 == 0x60:
            self.mtreg = self.mtreg & 0xE0 | op & 0x1F
        elif op in (0x10, 0x11, 0x13, 0x20, 0x21, 0x23):
            self.on = True
            self.cleared = False
            self.mode = (op & 0x30 == 0x10, op & 0x0F == 0x01)

    def _count(self) -> int:
        if not self.on or self.cleared or self.mode is None:
            return 0
        lux = max(0.0, self.inputs.get("lux", 0.0))
        count = lux * 1.2 * self.mtreg / 69.0 * (2 if self.mode[1] else 1)
        return min(0xFFFF, round(count))

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the sample is taken at the first byte."""
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._count()
            out.append(self._cur >> (8 if self._ri == 0 else 0) & 0xFF)
            self._ri = (self._ri + 1) % 2
        if self.mode is not None and not self.mode[0] and self._ri == 0:
            self.on, self.mode = False, None   # one-time measurement: power down after the read
        return bytes(out)
