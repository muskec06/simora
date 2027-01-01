# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MB85RC256V behaviour (Fujitsu DS501-00017-3v0-E): 32768 bytes of FRAM with an EEPROM's commands.

Two address bytes, the top bit is not used. Each byte is stored as soon as it is acknowledged: no page, no write
cycle, no acknowledge polling; writes and reads roll over from 7FFFh to 0000h. Input `wp`: the WP pin; at 1 the array
is not written. The content stays over a reset of the board. A new part's content is not specified; the model starts
with 00h. The Device ID command (reserved address F8h) and endurance are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.i2cmem import I2cMemory  # noqa: E402


class Mb85rc256v(I2cMemory):
    DEFAULTS = {"wp": 0}
    ERASED = 0x00
    SECOND = (0x7C,)              # the device ID: F8h, the part's own address, F9h
    ID = bytes([0x00, 0xA5, 0x10])   # manufacturer 00Ah (Fujitsu), product 510h
    asked, at = False, 0

    def second_write(self, address: int, data: bytes):
        self.asked, self.at = bool(data) and data[0] >> 1 == self.i2c_address, 0

    def second_read(self, address: int, count: int) -> bytes:
        if not self.asked:
            return b"\xff" * count
        self.at += count
        return bytes(self.ID[i % 3] for i in range(self.at - count, self.at))

    def store(self, start: int, data: bytes):
        if self.current_inputs()["wp"]:
            return
        for i, b in enumerate(data):
            self.mem[(start + i) % self.SIZE] = b
        self.pointer = (start + len(data)) % self.SIZE
