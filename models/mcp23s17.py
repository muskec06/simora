# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MCP23S17 behaviour: the MCP23017 register set (models/mcp23017.py) behind the SPI framing of DS20001952C
3.2.3 and 3.3.2. With CS low the first byte is the opcode 0100 A2 A1 A0 R/W, the second the register address,
then data bytes, the address incrementing. The opcode's A2..A0 must match the address pins (input `hw_address`)
once IOCON.HAEN is set; with HAEN clear the device's address is 000 (3.5.6). An opcode for another address is
ignored: no writes, MISO stays high. Not modelled: the errata of early silicon (A2 high with HAEN = 0).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp23017 import IOCON, Mcp23017  # noqa: E402

HAEN = 0x08


class Mcp23s17(Mcp23017):
    def on_reset(self):
        self.inputs.setdefault("hw_address", 0.0)
        super().on_reset()

    def spi_select(self):
        self._phase, self._read, self._mine = 0, False, False

    def spi_exchange(self, byte: int) -> int:
        if self._phase == 0:
            self._phase = 1
            addr = int(self.inputs["hw_address"]) if self.regs[self.at(IOCON)] & HAEN else 0
            self._mine = byte & 0xF0 == 0x40 and (byte >> 1) & 7 == addr
            self._read = bool(byte & 1)
            return 0xFF
        if not self._mine:
            return 0xFF
        if self._phase == 1:
            self._phase = 2
            self.ptr = self.read_start = byte
            return 0xFF
        a = self.ptr
        self.ptr = (self.ptr + 1) & 0xFF
        if self._read:
            return self.on_read(a) if self.access.get(a) in ("ro", "rw") else 0
        if self.access.get(a) in ("rw", "wo"):
            self.regs[a] = byte
            self.on_write(a, byte)
        return 0xFF
