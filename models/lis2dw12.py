# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""LIS2DW12 behaviour (ST DS12020, driver constants from lis2dw12_reg.c).

Output: the input acceleration is scaled by 0.244 mg per digit at +-2 g (x2 for 4, 8 and 16 g) and left-justified
in 16 bits with 14 valid bits, which is what ST's lis2dw12_from_fsN_to_mg() undoes (>> 2). The 12-bit low-power
mode 1 (CTRL1 MODE = 00, LP_MODE = 00) clears the two lowest valid bits. Disabled power (ODR 0) holds DRDY low.

Data ready: DRDY (STATUS bit 0) is set when a sample is available and cleared by reading OUT_Z_H, the last
register of the sample. The output data rate is NOT modelled (the bus has no clock): the next sample is ready at
the next STATUS read after the previous one was consumed, or the next time slice (<= 0.1 s). Not modelled: the
interrupt pins, FIFO, wake-up, tap, free-fall, offsets, the filters and the temperature output (reads 0).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

CTRL1, CTRL2, CTRL6, STATUS, OUT_Z_H = 0x20, 0x21, 0x25, 0x27, 0x2D
SENS_MG = (0.244, 0.488, 0.976, 1.952)


class Lis2dw12(RegisterDevice):
    DEFAULTS = {"x_mg": 0.0, "y_mg": 0.0, "z_mg": 0.0}

    def on_reset(self):
        self.ready = False
        self._consumed = False

    def _sample(self):
        if self.regs[CTRL1] >> 4 == 0:   # power-down: the outputs keep the last sample (0 after power-up)
            return
        sens = SENS_MG[self.regs[CTRL6] >> 4 & 3]
        low12 = (self.regs[CTRL1] & 0x0F) == 0
        out = bytearray()
        for axis in ("x_mg", "y_mg", "z_mg"):
            digits = max(-8192, min(8191, round(self.current_inputs()[axis] / sens)))
            if low12:
                digits &= ~3
            out += ((digits << 2) & 0xFFFF).to_bytes(2, "little")
        a = self.reg_addr["out_x_l"]
        self.regs[a:a + 6] = out

    def _update(self):
        self.regs[STATUS] = 0x01 if self.ready and self.regs[CTRL1] >> 4 else 0

    def _new_sample(self):
        self._sample()
        self.ready = self.regs[CTRL1] >> 4 != 0
        self._consumed = False
        self._update()

    def on_write(self, addr, value):
        if addr == CTRL2 and value & 0x40:       # SOFT_RESET
            self.reset()
        elif addr in (CTRL1, CTRL6):
            self._new_sample()

    def on_input(self, name, value):
        self._new_sample()

    def on_read(self, addr):
        if addr == STATUS and self._consumed:
            self._new_sample()
        v = self.regs[addr]
        if addr == OUT_Z_H and self.ready and 0x28 <= self.read_start <= OUT_Z_H:
            self.ready, self._consumed = False, True
            self._update()
        return v

    def tick(self):
        if self._consumed:
            self._new_sample()
