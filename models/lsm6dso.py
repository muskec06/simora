# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""LSM6DSO behaviour (ST DS12140, driver constants from lsm6dso_reg.c).

Output: acceleration in 0.061 / 0.488 / 0.244 / 0.122 mg per digit for FS_XL 0 (2 g), 1 (16 g), 2 (4 g), 3 (8 g);
angular rate in 8.75 / 4.375 / 17.5 / 35 / 70 mdps per digit for 250 / 125 / 500 / 1000 / 2000 dps (CTRL2_G bits
3:1 as ST's driver reads them: 0, 1 = FS_125, 2, 4, 6). Each sensor with ODR 0 is powered down: its ready flag
stays low and its output holds.

Data ready: XLDA and GDA (STATUS_REG bits 0 and 1) are set when a sample is available; XLDA is cleared by reading
OUTZ_H_A (0x2D), GDA by reading OUTZ_H_G (0x27), each by a burst that began inside its own block. The output data
rate is NOT modelled (the bus has no clock): the next sample is ready at the next STATUS_REG read after the
accelerometer sample was consumed, or the next time slice (<= 0.1 s). Not modelled: interrupts, FIFO, the embedded
functions, the sensor hub, filters, offsets, the temperature output (reads 0) and the OIS interface.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

CTRL1_XL, CTRL2_G, CTRL3_C, STATUS = 0x10, 0x11, 0x12, 0x1E
OUTZ_H_G, OUTZ_H_A = 0x27, 0x2D
XL_MG = (0.061, 0.488, 0.122, 0.244)                 # indexed by FS_XL
G_MDPS = {0: 8.75, 1: 4.375, 2: 17.5, 4: 35.0, 6: 70.0}   # indexed by CTRL2_G bits 3:1


class Lsm6dso(RegisterDevice):
    DEFAULTS = {"ax_mg": 0.0, "ay_mg": 0.0, "az_mg": 0.0, "gx_dps": 0.0, "gy_dps": 0.0, "gz_dps": 0.0}

    def on_reset(self):
        self.xl_ready = self.g_ready = False
        self._consumed = False

    def _digits(self, value, sens):
        return max(-32768, min(32767, round(value / sens))).to_bytes(2, "little", signed=True)

    def _sample(self):
        a = self.reg_addr
        if self.regs[CTRL1_XL] >> 4:
            sens = XL_MG[self.regs[CTRL1_XL] >> 2 & 3]
            self.regs[a["outx_l_a"]:a["outx_l_a"] + 6] = b"".join(
                self._digits(self.current_inputs()[k], sens) for k in ("ax_mg", "ay_mg", "az_mg"))
        if self.regs[CTRL2_G] >> 4:
            sens = G_MDPS.get(self.regs[CTRL2_G] >> 1 & 7, 8.75)
            self.regs[a["outx_l_g"]:a["outx_l_g"] + 6] = b"".join(
                self._digits(self.current_inputs()[k] * 1000.0, sens) for k in ("gx_dps", "gy_dps", "gz_dps"))

    def _update(self):
        self.regs[STATUS] = (1 if self.xl_ready else 0) | (2 if self.g_ready else 0)

    def _new_sample(self):
        self._sample()
        self.xl_ready = self.regs[CTRL1_XL] >> 4 != 0
        self.g_ready = self.regs[CTRL2_G] >> 4 != 0
        self._consumed = False
        self._update()

    def on_write(self, addr, value):
        if addr == CTRL3_C and value & 1:          # SW_RESET
            self.reset()
        elif addr in (CTRL1_XL, CTRL2_G):
            self._new_sample()

    def on_input(self, name, value):
        self._new_sample()

    def on_read(self, addr):
        if addr == STATUS and self._consumed:
            self._new_sample()
        v = self.regs[addr]
        if addr == OUTZ_H_G and self.g_ready and 0x22 <= self.read_start <= OUTZ_H_G:
            self.g_ready = False
        if addr == OUTZ_H_A and self.xl_ready and 0x28 <= self.read_start <= OUTZ_H_A:
            self.xl_ready, self._consumed = False, True
        self._update()
        return v

    def tick(self):
        if self._consumed:
            self._new_sample()
