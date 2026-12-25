# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX6675 behaviour (Maxim rev. 2, figure 1b).

Chip select falling latches a 16-bit word and the part shifts it out MSB first: D15 dummy 0, D14..D3 temperature
(12 bit, 0.25 C per digit, clipped to 0..1023.75 C), D2 thermocouple open, D1 device ID 0, D0 three-state 0.
Bytes after the second read 0. The 0.17..0.22 s conversion time is NOT modelled: every select sees the current inputs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Max6675(RegisterDevice):
    SPI_MODES = (0,)   # the first bit is out when CS falls and SCK is low; the next ones follow falling edges
    DEFAULTS = {"thermocouple_c": 0.0, "open": 0.0}

    def on_reset(self):
        self.spi_select()

    def word(self) -> int:
        t = max(0, min(4095, round(self.current_inputs()["thermocouple_c"] / 0.25)))
        return t << 3 | (4 if self.current_inputs()["open"] else 0)

    def spi_select(self):
        self._frame = self.word().to_bytes(2, "big")
        self._pos = 0

    def spi_exchange(self, byte: int) -> int:
        out = self._frame[self._pos] if self._pos < 2 else 0
        self._pos += 1
        return out
