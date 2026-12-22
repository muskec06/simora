# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PCA9555 (NXP) / TCA9555 (TI) behaviour: 16-bit I2C I/O expander with a command byte.

Registers (command byte 0..7): input port 0/1, output port 0/1 (power-on 0xFF), polarity inversion 0/1 (0x00),
configuration 0/1 (0xFF: every pin an input). The first byte of a write is the command; further bytes go to the
register and then to the other register of its pair (0<->1, 2<->3, ...), and so do reads. An input register
returns the pin levels (an output pin's level is its output bit; an input pin's what the outside drives: inputs
`port0`/`port1`, default all high), XOR the polarity bits.

INT (open drain, active low): asserted while an input pin of a port differs from what that port's input register
returned at its last read; a read of that input register, or the pin going back, releases it. Released reads 1.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

INPUT, OUTPUT, POLARITY, CONFIG = 0, 2, 4, 6


class Pca9555(RegisterDevice):
    def on_reset(self):
        self.inputs.setdefault("port0", 255.0)
        self.inputs.setdefault("port1", 255.0)
        self.reg8 = [0x00, 0x00, 0xFF, 0xFF, 0x00, 0x00, 0xFF, 0xFF]
        self.cmd = 0
        self.seen = [self._level(0), self._level(1)]
        self._int()

    def _level(self, port: int) -> int:
        ext = int(self.inputs[f"port{port}"]) & 0xFF
        cfg = self.reg8[CONFIG + port]
        return (ext & cfg | self.reg8[OUTPUT + port] & ~cfg) & 0xFF

    def _int(self):
        diff = any((self._level(p) ^ self.seen[p]) & self.reg8[CONFIG + p] for p in (0, 1))
        self.set_line("int", 0 if diff else 1)

    def on_input(self, name, value):
        self._int()

    def i2c_write(self, data: bytes):
        if not data:
            return
        self.cmd = data[0] & 7
        for b in data[1:]:
            if self.cmd >= OUTPUT:            # the input registers ignore writes
                self.reg8[self.cmd] = b
            self.cmd ^= 1
        self._int()

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            c = self.cmd
            if c < OUTPUT:
                lv = self._level(c)
                self.seen[c] = lv
                out.append(lv ^ self.reg8[POLARITY + c])
            else:
                out.append(self.reg8[c])
            self.cmd ^= 1
        self._int()
        return bytes(out)
