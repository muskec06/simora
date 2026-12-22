# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PCF8574 / PCF8574A behaviour (NXP datasheet rev. 5, sections 8.1 to 8.3).

Quasi-bidirectional port: one data byte written after the address sets the output latch (power-on: 0xFF);
a read returns the pin levels, which is the latch ANDed with what the outside world drives (a pin written
low sinks current and reads low; a pin written high is a weak pull-up the outside may pull low). The input
`pins` is the level the outside drives, one bit per pin (0xFF: nothing pulls low).

INT (8.3, open drain, active low): asserted while the pins differ from what the port showed at the last
read or write; a read or a write of the port resets it, and so does a pin going back to that level. The
line is 1 when released (the pull-up the datasheet asks for). The model resets it when the transfer is
handled, not at the ACK edge the datasheet names; the bridge's answer carries the change, so the MCU pin
follows on the same bus cycle.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Pcf8574(RegisterDevice):
    def on_reset(self):
        self.latch = 0xFF
        self.inputs.setdefault("pins", 255.0)
        self.seen = self._level()
        self._int()

    def _level(self) -> int:
        return self.latch & int(self.inputs["pins"]) & 0xFF

    def _int(self):
        self.set_line("int", 0 if self._level() != self.seen else 1)

    def on_input(self, name, value):
        self._int()

    def i2c_write(self, data: bytes):
        if data:
            self.latch = data[-1]          # a longer write keeps the last byte, like the real part
            self.seen = self._level()
            self._int()

    def i2c_read(self, count: int) -> bytes:
        level = self._level()
        self.seen = level
        self._int()
        return bytes([level]) * count
