# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""16x2 HD44780 LCD behind a PCF8574 backpack.

Backpack: each byte written to the PCF8574 sets its port: P0 RS, P1 RW, P2 E, P3 backlight, P4-P7 D4-D7.
The HD44780 takes the data lines on the falling edge of E. After power-up it is in 8-bit mode (function set
DL = 1); the D0-D3 lines are not wired on the backpack, so the firmware sends 0x3 three times and 0x2 (the
datasheet's initialisation by instruction), and from then on every byte is two nibbles, high first.
DDRAM: line 1 at 0x00-0x27, line 2 at 0x40-0x67 (2-line mode); a 16-column panel shows 16 addresses from the
display shift on. Character ROM A00: 0x20-0x7D as ASCII except 0x5C (yen), 0x7E (right arrow), 0x7F (left
arrow); 0x00-0x07 are the CGRAM characters (drawn as a block here). Reads return the busy flag as 0.
Strict (default): nothing is taken in the first 40 ms after power-up, and E strobes while clear display or
return home run (1.52 ms) are dropped, as the controller ignores them; `dropped` counts them. Other
instructions take 37 us, less than one I2C byte at 100 kHz.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

RS, RW, E, BL = 0x01, 0x02, 0x04, 0x08
COLS = 16
ROM = {0x5C: "¥", 0x7E: "→", 0x7F: "←"}


def char(code: int) -> str:
    if code < 0x08:
        return "█"
    if code in ROM:
        return ROM[code]
    return chr(code) if 0x20 <= code < 0x7E else "░"


class Lcd1602(RegisterDevice):
    def on_reset(self):
        self.port = 0xFF            # PCF8574 power-on latch
        self.eight_bit = True
        self.half = None            # high nibble waiting for its low nibble
        self.two_lines = False
        self.ddram = [0x20] * 0x68
        self.ac = 0
        self.inc = True
        self.shift_on_write = False
        self.shift = 0
        self.on = False
        self.cursor = self.blink = False
        self.cgram_mode = False
        self.busy_until = 0.040     # HD44780U: more than 40 ms after VCC rises
        self.dropped = 0

    # --- PCF8574 port ---
    def i2c_write(self, data: bytes):
        for b in data:
            if self.port & E and not b & E and not self.port & RW:   # falling edge of E, write cycle
                if self.too_early(self.busy_until, "got a command", "is still busy and loses it"):
                    self.dropped += 1
                else:
                    self._nibble(self.port >> 4, bool(self.port & RS))
            self.port = b

    def i2c_read(self, count: int) -> bytes:
        return bytes([self.port & 0x0F]) * count   # D7 (busy) and the address nibbles read 0

    @property
    def backlight(self) -> bool:
        return bool(self.port & BL)

    # --- HD44780 ---
    def _nibble(self, n: int, rs: bool):
        if self.eight_bit:          # D0-D3 not wired: the nibble is the high half of an 8-bit transfer
            self._byte(n << 4, rs)
            return
        if self.half is None:
            self.half = n
            return
        byte, self.half = self.half << 4 | n, None
        self._byte(byte, rs)

    def _step(self, up: bool):
        a = self.ac + (1 if up else -1)
        if self.two_lines:
            a = {0x28: 0x40, 0x68: 0x00, -1: 0x67, 0x3F: 0x27}.get(a, a)
        else:
            a %= 0x50
        self.ac = a

    def _byte(self, b: int, rs: bool):
        if rs:
            if not self.cgram_mode:
                self.ddram[self.ac] = b
                self._step(self.inc)
                if self.shift_on_write:
                    self.shift += -1 if self.inc else 1   # the display moves the other way
            return
        if b & 0x80:
            self.ac, self.cgram_mode = b & 0x7F, False
        elif b & 0x40:
            self.cgram_mode = True
        elif b & 0x20:
            self.eight_bit = bool(b & 0x10)
            self.two_lines = bool(b & 0x08)
            self.half = None
        elif b & 0x10:
            right = bool(b & 0x04)
            if b & 0x08:
                self.shift += 1 if right else -1
            else:
                self._step(right)
        elif b & 0x08:
            self.on, self.cursor, self.blink = bool(b & 0x04), bool(b & 0x02), bool(b & 0x01)
        elif b & 0x04:
            self.inc, self.shift_on_write = bool(b & 0x02), bool(b & 0x01)
        elif b & 0x02:
            self.ac, self.shift = 0, 0
            self.busy_until = self.now + 1.52e-3
        elif b & 0x01:
            self.ddram = [0x20] * 0x68
            self.ac, self.shift, self.inc = 0, 0, True
            self.busy_until = self.now + 1.52e-3

    # --- what the panel shows ---
    def rows(self) -> list:
        rows = (0x00, 0x40) if self.two_lines else (0x00,)
        out = []
        for base in rows:
            span = 40 if self.two_lines else 80
            out.append("".join(char(self.ddram[base + (self.shift * -1 + i) % span]) for i in range(COLS)))
        return out + [" " * COLS] * (2 - len(out))

    def text(self) -> str:
        return "\n".join(self.rows()) if self.on else ""

    def lit(self, region=None) -> int:
        return sum(c != " " for c in self.text())

    def bitmap_sha256(self) -> str:
        import hashlib
        return hashlib.sha256(self.text().encode()).hexdigest()
