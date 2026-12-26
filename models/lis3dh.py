# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""LIS3DH behaviour (ST DS11486 rev 2).

Output: the input acceleration is scaled by the sensitivity of the selected full scale and resolution
(table 4: high-resolution 12 bit 1/2/4/12 mg per digit for 2/4/8/16 g, normal 10 bit 4/8/16/48 mg, low
power 8 bit 16/32/64/192 mg) and left-justified in 16 bits, like the part. Disabled axes read 0.

Data ready: ZYXDA (STATUS bit 3) is set when a sample is available and cleared by reading OUT_Z_H, the
last register of the sample. The output data rate is NOT modelled (the bus has no clock): the next sample
is ready at the next STATUS read or the next time slice (<= 0.1 s), whichever comes first; after a write to
CTRL_REG1 or CTRL_REG4 too (the part's first sample comes 1/ODR later, not during the write). INT1 follows
ZYXDA while CTRL_REG3 bit 4 is set, so a driver that waits for the data-ready interrupt sees one edge
per slice at most. Power-down (ODR 0) holds ZYXDA low.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SENS_MG = {  # (resolution bits) -> mg per digit for FS 2, 4, 8, 16 g
    12: (1, 2, 4, 12),
    10: (4, 8, 16, 48),
    8: (16, 32, 64, 192),
}
OUT_Z_H = 0x2D


class Lis3dh(RegisterDevice):
    DEFAULTS = {"x_mg": 0.0, "y_mg": 0.0, "z_mg": 0.0}

    def on_reset(self):
        self.ready = False
        self._consumed = False
        self._pending = False   # a configuration write: the next sample comes at a STATUS read or a slice
        self._update()

    def _mode_bits(self) -> int:
        lpen = self.regs[0x20] >> 3 & 1
        hr = self.regs[0x23] >> 3 & 1
        return 12 if hr and not lpen else 8 if lpen and not hr else 10

    def _sample(self):
        if self._power_down():   # the outputs keep the last sample (0 after power-up)
            return
        fs = self.regs[0x23] >> 4 & 3
        bits = self._mode_bits()
        sens = SENS_MG[bits][fs]
        en = self.regs[0x20] & 7
        out = bytearray()
        for i, axis in enumerate(("x_mg", "y_mg", "z_mg")):
            digits = round(self.current_inputs()[axis] / sens) if en >> i & 1 else 0
            digits = max(-(1 << (bits - 1)), min((1 << (bits - 1)) - 1, digits))
            raw = (digits << (16 - bits)) & 0xFFFF
            out += raw.to_bytes(2, "little")
        a = self.reg_addr["out_x_l"]
        self.regs[a:a + 6] = out

    def _power_down(self) -> bool:
        return self.regs[0x20] >> 4 == 0

    def draws(self):
        odr = self.regs[0x20] >> 4
        if odr == 0:
            return [("power-down", self.ua("power-down"), None)]
        state = "low power" if self._mode_bits() == 8 else "normal"
        return [(state, self.ua(state)[odr - 1] if odr < 10 else None, None)]

    def _update(self):
        self.regs[0x27] = 0x08 if self.ready and not self._power_down() else 0
        drdy = bool(self.regs[0x27] & 0x08) and bool(self.regs[0x22] & 0x10)
        self.set_line("int1", drdy)

    def _new_sample(self):
        self._sample()
        self.ready = not self._power_down()
        self._consumed = self._pending = False
        self._update()

    def on_write(self, addr, value):
        if addr in (0x20, 0x23):   # new rate or scale: the data follow, ZYXDA (and INT1) only with the next sample
            self._sample()
            self.ready, self._consumed, self._pending = False, False, not self._power_down()
            self._update()
        elif addr == 0x22:
            self._update()

    def on_input(self, name, value):
        self._new_sample()

    def on_read(self, addr):
        if addr == 0x27 and (self._consumed or self._pending):   # polled again: the next sample is in
            self._new_sample()
        v = self.regs[addr]
        if addr == OUT_Z_H and self.ready and 0x28 <= self.read_start <= OUT_Z_H:
            self.ready, self._consumed = False, True
            self._update()
        return v

    def tick(self):
        if self._consumed or self._pending:
            self._new_sample()
