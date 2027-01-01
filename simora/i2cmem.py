# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Base of the serial I2C memory models (models/eeprom_24lc256.py, models/mb85rc256v.py): two address bytes, a content
that stays over a reset of the board, sequential reads."""
from .model import RegisterDevice


class I2cMemory(RegisterDevice):
    SIZE = 32768
    ERASED = 0xFF     # content of a part never written

    def __init__(self, spec: dict):
        self.mem = bytearray([self.ERASED]) * self.SIZE   # before reset(): a reset must not erase it
        self.pointer = 0
        super().__init__(spec)

    def busy(self) -> bool:
        return False

    def refuses(self) -> bool:
        """A transfer with data comes now: whether it is lost."""
        return self.busy()

    def store(self, start: int, data: bytes):
        """The bytes after the address of one write."""
        raise NotImplementedError

    def i2c_write(self, data: bytes):
        if not data or self.refuses():   # an engine that cannot NACK the address still loses the write
            return
        if len(data) == 1:               # only the high address byte arrived: the low one is as it was
            self.pointer = (data[0] << 8 | self.pointer & 0xFF) % self.SIZE
            return
        self.pointer = (data[0] << 8 | data[1]) % self.SIZE
        if len(data) > 2:
            self.store(self.pointer, data[2:])

    def i2c_read(self, count: int) -> bytes:
        if self.refuses():
            return b"\xff" * count
        out = bytes(self.mem[(self.pointer + i) % self.SIZE] for i in range(count))
        self.pointer = (self.pointer + count) % self.SIZE
        return out
