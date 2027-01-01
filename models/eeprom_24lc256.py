# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""24LC256 behaviour (Microchip DS20001203Y, sections 5 to 8).

32768 bytes, two address bytes (the top bit is ignored). A write goes to the 64-byte page buffer: past the page's
end the data wraps to the start of the same page, and with more than 64 bytes the first ones are overwritten
(6.2). The write cycle starts at the STOP; TWC is given as a maximum only (5 ms), and the model takes all of it.
Meanwhile the part acknowledges nothing (7.0), neither writes nor reads. Input `wp`: the WP pin; at 1 a write is
acknowledged, stores nothing and starts no write cycle (6.3). Reads roll over from 7FFFh to 0000h (8.3). The content
starts erased (FFh) and stays over a reset of the board; a reset during a write cycle does not stop it.
Endurance, the loss of a page whose supply fails during the cycle, and the bus time-out are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.i2cmem import I2cMemory  # noqa: E402

PAGE = 64
TWC = 0.005

ASKS_AGAIN = 0.010   # s: a driver that polls asks again long before


class Eeprom24lc256(I2cMemory):
    DEFAULTS = {"wp": 0}

    refused = None   # the last time it did not answer: (when, how much too early)

    def on_reset(self):
        self.busy_until = getattr(self, "busy_until", -1.0)   # its own supply: the board's reset is not its reset

    def on_power_up(self):
        """Power lost inside a write cycle: the datasheet promises nothing for these bytes. Strict: erased, not yet programmed."""
        if self.busy():
            for at in self.written:
                self.mem[at] = self.ERASED
        self.busy_until = -1.0

    def busy(self) -> bool:
        return self.strict and self.now < self.busy_until

    def i2c_write_nack(self) -> bool:
        return self.refuses()

    def i2c_read_nack(self) -> bool:
        return self.refuses()

    def refuses(self) -> bool:
        """No answer inside a write cycle, with board.timing: warn too: to ask until it answers is the data sheet's way (acknowledge polling). Who does
        not ask again has lost that transfer, and that is told."""
        if self.warn and self.refused and self.now - self.refused[0] > ASKS_AGAIN:
            self.tell("was addressed", self.refused[1], "does not answer inside its write cycle, and nobody asked again: that transfer is lost")
            self.refused = None
        if self.busy():
            self.refused = (self.now, self.busy_until - self.now)
            return True
        if self.refused and self.now - self.refused[0] <= ASKS_AGAIN:
            self.refused = None
        return False

    def store(self, start: int, data: bytes):
        if self.current_inputs()["wp"]:
            return
        page = start // PAGE * PAGE
        self.written = [page + (start + i) % PAGE for i in range(len(data))]
        for at, b in zip(self.written, data):
            self.mem[at] = b
        self.pointer = page + (start + len(data)) % PAGE
        self.busy_until = self.now + TWC
