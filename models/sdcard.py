# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SD card in SPI mode (SD Physical Layer Simplified Specification 9.10, chapter 7) with a FAT16 volume.

The card is SDHC (block addressing, CCS = 1), 64 MiB, formatted at reset as a FAT16 "super floppy" (boot
sector at LBA 0, 2 KiB clusters, 512 root entries). Commands: CMD0, CMD8, CMD9 (CSD 2.0), CMD12, CMD13, CMD16,
CMD17, CMD18, CMD24, CMD25, CMD55, CMD58, CMD59, ACMD41 (idle for two calls, then ready); others answer
"illegal command". Data CRCs are sent as zeros and not checked (SPI mode default). Not modelled: timing (busy
lasts one byte), write protection, erase commands, SDSC byte addressing.

For scenarios: `read_file(path)` returns a file's bytes (8.3 names, subdirectories followed) or None;
`write_file(path, data)` puts a file in the root directory before the firmware reads it.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SECTORS = 131072            # 64 MiB
SPC, RESERVED, NFATS, ROOT_ENTRIES, FAT_SECTORS = 4, 1, 2, 512, 128
ROOT_START = RESERVED + NFATS * FAT_SECTORS
DATA_START = ROOT_START + ROOT_ENTRIES * 32 // 512
CLUSTERS = (SECTORS - DATA_START) // SPC


def name83(part: str) -> bytes:
    base, _, ext = part.upper().partition(".")
    return base[:8].ljust(8).encode() + ext[:3].ljust(3).encode()


class SdCard(RegisterDevice):
    DEFAULTS = {"present": 1.0}
    KEEPS = ("sec",)

    def on_reset(self):
        self.sec = {}           # LBA -> bytearray(512); absent = zeros
        self.idle = True
        self.acmd = False
        self.acmd41 = 0
        self.format()
        self.spi_select()

    # --- disk ---
    def block(self, lba: int) -> bytearray:
        return self.sec.setdefault(lba, bytearray(512))

    def format(self):
        b = self.block(0)
        b[0:3] = b"\xEB\x3C\x90"
        b[3:11] = b"SIMORA  "
        struct.pack_into("<HBHBHHBHHHII", b, 11, 512, SPC, RESERVED, NFATS, ROOT_ENTRIES, 0, 0xF8, FAT_SECTORS,
                         63, 255, 0, SECTORS)
        b[36:39] = b"\x80\x00\x29"
        b[39:43] = b"\x5A\x47\x5A\x54"
        b[43:54] = b"NO NAME    "
        b[54:62] = b"FAT16   "
        b[510:512] = b"\x55\xAA"
        for f in range(NFATS):
            fat = self.block(RESERVED + f * FAT_SECTORS)
            fat[0:4] = b"\xF8\xFF\xFF\xFF"

    def fat_get(self, c: int) -> int:
        off = c * 2
        return struct.unpack_from("<H", self.block(RESERVED + off // 512), off % 512)[0]

    def fat_set(self, c: int, v: int):
        off = c * 2
        for f in range(NFATS):
            struct.pack_into("<H", self.block(RESERVED + f * FAT_SECTORS + off // 512), off % 512, v)

    def chain(self, c: int) -> list:
        out = []
        while 2 <= c < 0xFFF8 and len(out) <= CLUSTERS:
            out.append(c)
            c = self.fat_get(c)
        return out

    def cluster_bytes(self, c: int) -> bytes:
        lba = DATA_START + (c - 2) * SPC
        return b"".join(bytes(self.block(lba + i)) for i in range(SPC))

    def entries(self, cluster: int | None):
        """Directory entries (name83, attr, first cluster, size) of the root (None) or a directory cluster chain."""
        if cluster is None:
            raw = b"".join(bytes(self.block(ROOT_START + i)) for i in range(DATA_START - ROOT_START))
        else:
            raw = b"".join(self.cluster_bytes(c) for c in self.chain(cluster))
        for i in range(0, len(raw), 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] == 0x0F:   # deleted, long-name piece
                continue
            yield e[0:11], e[11], struct.unpack_from("<H", e, 26)[0], struct.unpack_from("<I", e, 28)[0]

    def read_file(self, path: str):
        parts = [p for p in path.strip("/").split("/") if p]
        cluster = None
        for k, part in enumerate(parts):
            hit = next((x for x in self.entries(cluster) if x[0] == name83(part)), None)
            if hit is None:
                return None
            if k < len(parts) - 1:
                if not hit[1] & 0x10:
                    return None
                cluster = hit[2]
            else:
                if hit[1] & 0x10:
                    return None
                return b"".join(self.cluster_bytes(c) for c in self.chain(hit[2]))[:hit[3]]
        return None

    def write_file(self, path: str, data: bytes):
        name = name83(path.strip("/"))
        free = [c for c in range(2, CLUSTERS + 2) if self.fat_get(c) == 0]
        need = max(1, -(-len(data) // (SPC * 512)))
        use = free[:need]
        for i, c in enumerate(use):
            self.fat_set(c, use[i + 1] if i + 1 < len(use) else 0xFFFF)
            chunk = data[i * SPC * 512:(i + 1) * SPC * 512]
            for s in range(SPC):
                self.block(DATA_START + (c - 2) * SPC + s)[:] = chunk[s * 512:(s + 1) * 512].ljust(512, b"\0")
        for i in range(ROOT_ENTRIES):
            blk = self.block(ROOT_START + i * 32 // 512)
            o = i * 32 % 512
            if blk[o] in (0, 0xE5):
                blk[o:o + 32] = name + bytes([0x20]) + bytes(14) + struct.pack("<HI", use[0], len(data))
                return
        raise ValueError("root directory full")

    # --- SPI ---
    def spi_select(self):
        self.cmd = bytearray()
        self.out = bytearray()  # bytes queued for MISO
        self.rx_state = None    # None, "token" (wait FEh/FCh), "data"
        self.wblock = bytearray()
        self.wlba = 0
        self.multi = None       # ("r", lba) during CMD18, ("w", lba) during CMD25

    def spi_deselect(self):
        pass

    def present(self) -> bool:
        return self.current_inputs()["present"] >= 0.5

    def spi_exchange(self, b: int) -> int:
        if not self.present():
            return 0xFF
        miso = self.out.pop(0) if self.out else 0xFF
        if self.rx_state == "token":
            if b == 0xFE or b == 0xFC:
                self.rx_state, self.wblock = "data", bytearray()
            elif b == 0xFD and self.multi:      # stop transmission token of CMD25
                self.multi, self.rx_state = None, None
                self.out += b"\xFF\x00\xFF"      # busy one byte
            return miso
        if self.rx_state == "data":
            self.wblock.append(b)
            if len(self.wblock) == 514:          # 512 data + 2 CRC
                self.block(self.wlba)[:] = self.wblock[:512]
                self.out += b"\x05\x00"          # data accepted, then busy for one byte
                if self.multi:
                    self.wlba += 1
                    self.rx_state = "token"
                else:
                    self.rx_state = None
            return miso
        if self.multi and self.multi[0] == "r" and not self.cmd and b == 0xFF and not self.out:
            self.queue_block(self.wlba)
            self.wlba += 1
            return miso
        if not self.cmd and not (b & 0xC0 == 0x40):
            return miso
        self.cmd.append(b)
        if len(self.cmd) == 6:
            self.command(self.cmd[0] & 0x3F, struct.unpack(">I", self.cmd[1:5])[0])
            self.cmd = bytearray()
        return miso

    def r1(self, extra: bytes = b"", status: int | None = None):
        r = (0x01 if self.idle else 0x00) if status is None else status
        self.out += b"\xFF" + bytes([r]) + extra

    def queue_block(self, lba: int):
        self.out += b"\xFF\xFE" + bytes(self.block(lba)) + b"\x00\x00"

    def command(self, cmd: int, arg: int):
        acmd, self.acmd = self.acmd, False
        if cmd == 12:                            # stop CMD18
            self.multi, self.out = None, bytearray()
            self.r1(b"\xFF")
            return
        if self.multi:
            self.multi = None
        if cmd == 0:
            self.idle, self.acmd41 = True, 0
            self.r1()
        elif cmd == 8:
            self.r1(bytes([0, 0, (arg >> 8) & 0x0F, arg & 0xFF]))
        elif cmd == 55:
            self.acmd = True
            self.r1()
        elif cmd == 41 and acmd:
            self.acmd41 += 1
            if self.acmd41 >= 2 and arg & 0x40000000:
                self.idle = False
            self.r1()
        elif cmd == 58:
            ocr = 0x80FF8000 | (0x40000000 if not self.idle else 0)
            self.r1(struct.pack(">I", ocr))
        elif cmd in (16, 59):
            self.r1()
        elif cmd == 13:
            self.r1(b"\x00")
        elif self.idle:
            self.r1(status=0x05)                 # illegal before initialization ends
        elif cmd == 9:                           # CSD 2.0: C_SIZE = sectors / 1024 - 1
            csd = bytearray(16)
            csd[0] = 0x40
            csd[3] = 0x32
            csd[4], csd[5] = 0x5B, 0x59
            c = SECTORS // 1024 - 1
            csd[7], csd[8], csd[9] = (c >> 16) & 0x3F, (c >> 8) & 0xFF, c & 0xFF
            csd[10], csd[11], csd[15] = 0x7F, 0x80, 0x01
            self.r1()
            self.out += b"\xFF\xFE" + bytes(csd) + b"\x00\x00"
        elif cmd == 17 and arg < SECTORS:
            self.r1()
            self.queue_block(arg)
        elif cmd == 18 and arg < SECTORS:
            self.r1()
            self.queue_block(arg)
            self.multi, self.wlba = ("r", arg), arg + 1
        elif cmd in (24, 25) and arg < SECTORS:
            self.r1()
            self.wlba, self.rx_state = arg, "token"
            if cmd == 25:
                self.multi = ("w", arg)
        elif cmd in (17, 18, 24, 25):
            self.r1(status=0x40)                 # address error
        else:
            self.r1(status=0x04)                 # illegal command
