# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MCP4725 behaviour (Microchip DS22039D).

Writes: two bytes are the fast mode (C2 C1 = 00, PD1 PD0, D11..D8, then D7..D0) and set the DAC register;
three bytes are the register write (C2 C1 C0 = 010: DAC; 011: DAC and EEPROM; first byte also holds PD1 PD0, then
D11..D4 and D3..D0 << 4). Reads return five bytes: status (bit 7 RDY, 0 while an EEPROM write runs, bits 2:1
PD), DAC D11..D4, D3..D0 << 4, EEPROM (PD in bits 6:5, D11..D8), EEPROM D7..D0. Power-up: the EEPROM
value (default 800h, PD 00) is loaded into the DAC. The EEPROM write takes 25 ms of virtual time (RDY = 0).
The output voltage is not an observable: a scenario checks the bytes written, and readback gives the DAC code.
Power-down resistors, the general call and the address pins' effect on the address are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

WRITE_TIME = 0.025


class Mcp4725(RegisterDevice):
    KEEPS = ("eeprom", "eeprom_pd")

    def on_power_up(self):
        self.dac, self.pd = self.eeprom, self.eeprom_pd

    def on_reset(self):
        self.eeprom, self.eeprom_pd = 0x800, 0
        self.dac, self.pd = self.eeprom, self.eeprom_pd
        self.busy_until = -1.0
        self._ri = 0
        self._last_read = -1.0

    def i2c_write(self, data: bytes):
        self._ri = 0
        if len(data) == 2:                       # fast mode
            self.pd = data[0] >> 4 & 3
            self.dac = (data[0] & 0x0F) << 8 | data[1]
        elif len(data) >= 3:
            cmd = data[0] >> 5 & 7
            if cmd in (2, 3):
                self.pd = data[0] >> 1 & 3
                self.dac = data[1] << 4 | data[2] >> 4
                if cmd == 3:
                    self.eeprom, self.eeprom_pd = self.dac, self.pd
                    self.busy_until = self.now + WRITE_TIME

    def _frame(self) -> bytes:
        rdy = 0x80 if self.now >= self.busy_until else 0
        return bytes([rdy | self.pd << 1, self.dac >> 4, (self.dac & 0x0F) << 4,
                      self.eeprom_pd << 5 | self.eeprom >> 8, self.eeprom & 0xFF])

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time. A read starts a new frame after a write or after a pause of
        0.5 ms of virtual time, so the 1-byte status read of an EEPROM wait does not shift the next 5-byte read."""
        out = bytearray()
        if self.now - self._last_read > 0.0005:
            self._ri = 0
        self._last_read = self.now
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._frame()
            out.append(self._cur[self._ri])
            self._ri = (self._ri + 1) % 5
        return bytes(out)
