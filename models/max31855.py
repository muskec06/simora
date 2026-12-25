# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX31855 behaviour (Maxim/Analog Devices rev. 6, table 2).

Chip select falling latches a 32-bit word and the part shifts it out MSB first, whatever MOSI carries: D31..D18
thermocouple temperature (14 bit, signed, 0.25 C per digit), D17 0, D16 fault (set when any of D2..D0 is),
D15..D4 cold-junction temperature (12 bit, signed, 0.0625 C per digit), D3 0, D2 short to VCC, D1 short to GND,
D0 open circuit. Bytes after the fourth read 0. The conversion time (about 100 ms) and the 70 ms update
period are NOT modelled: every select sees the current inputs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Max31855(RegisterDevice):
    SPI_MODES = (0,)   # the first bit is out when CS falls and SCK is low; the next ones follow falling edges
    DEFAULTS = {"thermocouple_c": 0.0, "internal_c": 25.0, "fault": 0.0}

    def on_reset(self):
        self.spi_select()

    def word(self) -> int:
        tc = max(-8192, min(8191, round(self.current_inputs()["thermocouple_c"] / 0.25))) & 0x3FFF
        cj = max(-2048, min(2047, round(self.current_inputs()["internal_c"] / 0.0625))) & 0xFFF
        fault = int(self.current_inputs()["fault"]) & 7
        return tc << 18 | (1 << 16 if fault else 0) | cj << 4 | fault

    def spi_select(self):
        self._frame = self.word().to_bytes(4, "big")
        self._pos = 0

    def spi_exchange(self, byte: int) -> int:
        out = self._frame[self._pos] if self._pos < 4 else 0
        self._pos += 1
        return out
