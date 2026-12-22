# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""TCA9548A behaviour (TI SCPS207, 8.3 and 8.6).

The control register has no address: a write's data byte sets it (bit n connects channel n; several bits may be
set; of more bytes the last is kept), a read returns it. A new setting takes effect at the STOP, so the channels
change between transfers. Power-up: 0x00, every channel off. The parts behind it are routed by simora/i2cmux.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


class Tca9548a(RegisterDevice):
    def on_reset(self):
        self.control = 0x00    # what reads back
        self.active = 0x00     # the channels connected now (the control value at the last STOP)

    def i2c_write(self, data: bytes):
        if data:
            self.control = data[-1]

    def i2c_read(self, count: int) -> bytes:
        return bytes([self.control]) * count

    def i2c_stop(self):
        self.active = self.control
