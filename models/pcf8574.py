"""PCF8574 / PCF8574A behaviour (NXP datasheet rev. 5, sections 8.1 and 8.2).

Quasi-bidirectional port: one data byte written after the address sets the output latch (power-on: 0xFF);
a read returns the pin levels, which is the latch ANDed with what the outside world drives (a pin written
low sinks current and reads low; a pin written high is a weak pull-up the outside may pull low). The input
`pins` is the level the outside drives, one bit per pin (0xFF: nothing pulls low). The interrupt output
and its latching are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Pcf8574(RegisterDevice):
    def on_reset(self):
        self.latch = 0xFF
        self.inputs.setdefault("pins", 255.0)

    def i2c_write(self, data: bytes):
        if data:
            self.latch = data[-1]          # a longer write keeps the last byte, like the real part

    def i2c_read(self, count: int) -> bytes:
        level = self.latch & int(self.inputs["pins"]) & 0xFF
        return bytes([level]) * count
