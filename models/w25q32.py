# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""W25Q32JV behaviour (Winbond datasheet rev. H, section 8): standard-SPI instructions only.

Implemented: 9Fh JEDEC ID (EF 40 16), 90h manufacturer/device ID (EF 15), ABh release power-down /
device ID (15), 05h/35h/15h status registers 1-3, 06h/04h write enable/disable, 03h read, 0Bh fast read,
02h page program (wraps within the 256-byte page), 20h 4 KiB sector erase, 52h 32 KiB and D8h 64 KiB block
erase, C7h/60h chip erase, B9h power-down, 66h/99h reset.

Strict timing: after a program or an erase BUSY (status bit 0) and WEL read 1 for the maximum time of the AC characteristics: page 3 ms,
sector 400 ms, 32 KiB block 1.6 s, 64 KiB block 2 s, chip 50 s. Until then every other instruction but the status reads is ignored,
so a read answers FFh. The part keeps its new content from the start of that time. Lenient: BUSY never reads 1. A program or
erase without write enable is ignored, as on the part; write enable is cleared after each. Other
instructions answer FFh (DO is high impedance).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SIZE = 4 * 1024 * 1024
JEDEC = (0xEF, 0x40, 0x16)
DEVICE_ID = 0x15
ERASE = {0x20: 4096, 0x52: 32768, 0xD8: 65536}
MAX_S = {0x02: 0.003, 0x20: 0.4, 0x52: 1.6, 0xD8: 2.0, 0xC7: 50.0, 0x60: 50.0}   # tPP, tSE, tBE1, tBE2, tCE
STATUS = (0x05, 0x35, 0x15)


class W25q32(RegisterDevice):
    KEEPS = ("mem",)

    def on_reset(self):
        self.mem = {}           # 4 KiB sector number -> bytearray; absent = erased (all FFh)
        self.sr = [0x00, 0x02, 0x60]   # status registers 1..3 at power-up (QE set on -IQ parts: here 02h)
        self.wel = False
        self.powered_down = False
        self.busy_until = 0.0
        self.spi_select()

    def busy(self) -> bool:
        return self.strict and self.now < self.busy_until

    def begin_busy(self, c: int):
        self.busy_until = self.now + MAX_S[c]
        self.wel = False

    # --- memory ---
    def read_byte(self, a: int) -> int:
        s = self.mem.get((a % SIZE) // 4096)
        return s[a % 4096] if s else 0xFF

    def program_byte(self, a: int, v: int):
        a %= SIZE
        s = self.mem.setdefault(a // 4096, bytearray(b"\xff" * 4096))
        s[a % 4096] &= v   # NOR: programming only clears bits

    def erase(self, a: int, size: int):
        start = (a % SIZE) // size * size
        for n in range(start // 4096, (start + size) // 4096):
            self.mem.pop(n, None)

    # --- SPI ---
    def spi_select(self):
        self.cmd, self.n, self.addr, self.page = None, 0, 0, []

    def spi_exchange(self, b: int) -> int:
        if self.cmd is None:
            lost = b not in STATUS and self.too_early(self.busy_until, f"got the command {b:02X}h", "still writes or erases and ignores it")
            self.cmd, self.n = 0x00 if lost else b, 1   # 00h: no instruction
            if self.cmd in (0x06, 0x04) and not self.powered_down:
                self.wel = b == 0x06
            return 0xFF
        c, i = self.cmd, self.n
        self.n += 1
        if self.powered_down and c != 0xAB:
            return 0xFF
        if c == 0x9F:
            return JEDEC[i - 1] if i <= 3 else 0xFF
        if c == 0x90:   # 3 address bytes (000000h: manufacturer first), then the two IDs repeating
            if i <= 3:
                self.addr = (self.addr << 8) | b
                return 0xFF
            pair = (0xEF, DEVICE_ID) if self.addr & 1 == 0 else (DEVICE_ID, 0xEF)
            return pair[(i - 4) % 2]
        if c == 0xAB:   # 3 dummy bytes, then the device ID; also leaves power-down
            self.powered_down = False
            return DEVICE_ID if i > 3 else 0xFF
        if c in STATUS:
            sr = self.sr[{0x05: 0, 0x35: 1, 0x15: 2}[c]]
            return (sr | (0x03 if self.busy() else 0x02 if self.wel else 0)) if c == 0x05 else sr
        if c in (0x03, 0x0B, 0x02) or c in ERASE:
            if i <= 3:
                self.addr = (self.addr << 8) | b
                return 0xFF
            if c == 0x0B and i == 4:   # one dummy byte
                return 0xFF
            if c in (0x03, 0x0B):
                a = self.addr
                self.addr += 1
                return self.read_byte(a)
            if c == 0x02:
                self.page.append(b)
            return 0xFF
        return 0xFF

    def spi_deselect(self):
        c = self.cmd
        if c == 0xB9:
            self.powered_down = True
        elif c in (0x66, 0x99):
            self.wel = False
        elif self.wel and c == 0x02 and self.n > 4:
            page, skip = self.addr & ~0xFF, max(0, len(self.page) - 256)   # more than a page: the
            for k, v in enumerate(self.page[skip:], skip):                   # address wraps, last 256 stay
                self.program_byte(page + ((self.addr + k) & 0xFF), v)
            self.begin_busy(c)
        elif self.wel and c in ERASE and self.n >= 4:
            self.erase(self.addr, ERASE[c])
            self.begin_busy(c)
        elif self.wel and c in (0xC7, 0x60):
            self.mem.clear()
            self.begin_busy(c)
        self.spi_select()
