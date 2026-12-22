# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PCA9685 behaviour (NXP PCA9685 rev. 4).

Registers as the datasheet's table 4 for the 16 channels, MODE1, MODE2 and PRE_SCALE. PRE_SCALE is writable only
while MODE1.SLEEP (bit 4) is set, as the chip does (7.3.5); a write while awake is ignored. The 16 channel
registers read back what was written (auto-increment is always on, as MODE1.AI is the only way the Verino driver
writes them). The outputs themselves are not modelled: a scenario checks the bytes the driver writes
(`expect: {i2c: {device, write: [...]}}`). The oscillator start time, RESTART, the all-call and sub-addresses,
EXTCLK, OE and the output change timing are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

MODE1, PRESCALE, SLEEP = 0x00, 0xFE, 0x10


class Pca9685(RegisterDevice):
    def on_reset(self):
        self._pre = 0x1E

    def on_write(self, addr, value):
        if addr == PRESCALE:
            if self.regs[MODE1] & SLEEP:
                self._pre = value
            else:
                self.regs[PRESCALE] = self._pre
