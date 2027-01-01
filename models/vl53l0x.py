# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""VL53L0X behaviour, derived from the register use of Pololu vl53l0x-arduino (see vl53l0x.yaml).

Every byte address not listed in the yaml is a plain read/write register, per page (0xFF selects the page;
the driver uses pages 0, 1, 6 and 7). Page 7: writing 0x83 = 00h starts the SPAD-info read, a read of 0x83
then returns nonzero, and 0x92 holds the SPAD count and type (the model answers 5 aperture SPADs).
Page 0: writing SYSRANGE_START with bit 0 starts a measurement (or a reference calibration); bit 0 reads back
clear, and after MEASUREMENT_S RESULT_INTERRUPT_STATUS becomes 04h (new sample) with the range at 1Eh/1Fh.
SYSTEM_INTERRUPT_CLEAR = 01h clears it; in back-to-back mode (bit 1) the next result follows after MEASUREMENT_S.
This tests the driver flow, not the chip: see fidelity.not_modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SYSRANGE_START, INTERRUPT_CLEAR, INTERRUPT_STATUS, RANGE, PAGE = 0x00, 0x0B, 0x13, 0x1E, 0xFF
MEASUREMENT_S = 0.030
SPAD_INFO = 0x80 | 5      # aperture type, 5 SPADs (a model choice)
REVISION = 0xC2
# Page 7, register 94h: which word of the part's own memory the strobe (83h) puts at 90h..93h. 6Bh: reference SPADs; 24h, 25h: which of them are good.
NVM = {0x6B: bytes([0, 0, SPAD_INFO, 0]), 0x24: b"\xff" * 4, 0x25: b"\xff\xff\0\0"}
# What stands at 14h..1Dh beside the range: status 11 (valid), 16 SPADs (8.8), signal 10 and ambient 0.1 MCPS (9.7); ST's API makes its range status of them
RESULT = bytes([11 << 3, 0, 0x10, 0x00, 0, 0, 0x05, 0x00, 0x00, 0x0D])
SPAD_MCPS = 4             # the reference signal of one enabled SPAD: 5 of them give the 20 MCPS that ST's API looks for (a model choice)


class Vl53l0x(RegisterDevice):
    DEFAULTS = {"distance_mm": 0.0}

    def __init__(self, spec: dict):
        super().__init__(spec)
        for a in range(256):
            self.access.setdefault(a, "rw")

    def on_reset(self):
        self.pages = {0: self.regs}
        self.ready_at = None      # virtual time the running measurement ends
        self.continuous = False
        self.regs[REVISION] = 0x10   # cut 1.1

    def _page(self) -> int:
        return self.regs[PAGE]

    def _switch(self, page: int):
        cur = self.regs
        nxt = self.pages.setdefault(page, bytearray(256))
        nxt[PAGE] = page
        if nxt is not cur:
            self.regs = nxt

    def _start(self):
        self.ready_at = self.now + (MEASUREMENT_S if self.strict else 0.0)
        self.pages[0][INTERRUPT_STATUS] = 0
        self._update()

    def _update(self):
        p0 = self.pages[0]
        if self.ready_at is not None and self.now >= self.ready_at:
            self.ready_at = None
            mm = round(self.current_inputs()["distance_mm"])
            p0[RANGE:RANGE + 2] = mm.to_bytes(2, "big")
            p0[0x14:0x14 + len(RESULT)] = RESULT
            self.pages.setdefault(1, bytearray(256))[0xB6:0xB8] = (sum(b.bit_count() for b in p0[0xB0:0xB6]) * SPAD_MCPS << 7).to_bytes(2, "big")
            p0[INTERRUPT_STATUS] = 0x04

    def on_write(self, addr, value):
        if addr == PAGE:
            self._switch(value)
            return
        page = self._page()
        if page == 7 and addr == 0x83 and value == 0x00:
            self.regs[0x83] = 0x10            # the word is ready at the next read
            self.regs[0x90:0x94] = NVM.get(self.regs[0x94], bytes(4))
        elif page == 0 and addr == SYSRANGE_START:
            self.continuous = bool(value & 0x06)
            if value & 0x07:                  # single shot, back to back (02h), timed (04h)
                self._start()
            else:
                self.ready_at = None
            self.regs[SYSRANGE_START] = value & ~0x01   # start bit reads back clear (measurement accepted)
        elif page == 0 and addr == INTERRUPT_CLEAR and value & 0x01:
            self.regs[INTERRUPT_STATUS] = 0
            if self.continuous:
                self._start()

    def on_read(self, addr):
        if self._page() == 0 and addr == RANGE and self.warn and self.ready_at is not None and not self.continuous \
                and not self.too_early(self.ready_at, "had its result read", "still gives the distance before this one"):
            self.ready_at = min(self.ready_at, self.now)
            self._update()
        if self._page() == 0 and addr == INTERRUPT_STATUS:
            self._update()
        return self.regs[addr]

    def tick(self):
        self._update()
