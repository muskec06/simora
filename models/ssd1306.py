# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SSD1306 behaviour (datasheet rev 1.1): I2C control bytes, the command set a driver uses, GDDRAM with the
three addressing modes, segment remap, COM scan direction, inverse, all-on, display on/off and contrast.

The display is what the person would see on the common 0.96" module, which is wired so that A1h + C8h
(the settings Adafruit's and Verino's drivers use) give an upright picture; the datasheet defaults A0h/C0h
then show it rotated by 180 degrees. `pixels()` applies remap, scan direction, inversion and the on/off state. `png()` writes it (grayscale, scaled), `bitmap_sha256()` is a stable key for golden comparisons.

Not modelled: scrolling, the charge pump's effect (the display works with it off), timing. The I2C write
stream must not exceed 64 bytes per transaction on QEMU (its bridge splits longer ones).
"""
import hashlib
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

ARGS = {0x20: 1, 0x21: 2, 0x22: 2, 0x81: 1, 0x8D: 1, 0xA8: 1, 0xD3: 1, 0xD5: 1, 0xD9: 1, 0xDA: 1, 0xDB: 1,
        0x26: 6, 0x27: 6, 0x29: 5, 0x2A: 5, 0xA3: 2}


class Ssd1306(RegisterDevice):
    def on_reset(self):
        d = self.spec.get("display", {})
        self.w, self.full_h = d.get("width", 128), d.get("height", 64)
        self.gddram = [bytearray(self.w) for _ in range(8)]
        self.on = False
        self.all_on = False
        self.inverse = False
        self.contrast = 0x7F
        self.remap = False        # A1h: column 0 mapped to SEG127
        self.flip = False         # C8h: scan from COM[N-1] to COM0
        self.mux = self.full_h    # visible rows (A8h sets mux - 1)
        self.mode = 2             # 0 horizontal, 1 vertical, 2 page (reset default)
        self.col, self.page = 0, 0
        self.col_range, self.page_range = (0, self.w - 1), (0, 7)
        self._pending, self._need = None, 0
        self.commands = 0
        self.data_bytes = 0
        self._lit_at, self._lit = None, 0   # draws()

    # --- I2C: control byte (Co, D/C#), then bytes ---
    def i2c_write(self, data: bytes):
        if not data:
            return
        i = 0
        while i < len(data):
            ctrl = data[i]
            i += 1
            is_data = bool(ctrl & 0x40)
            if ctrl & 0x80:                        # Co=1: one byte, then another control byte
                if i < len(data):
                    self._byte(is_data, data[i])
                    i += 1
            else:                                  # Co=0: the rest of the write is data or commands
                for b in data[i:]:
                    self._byte(is_data, b)
                i = len(data)

    def i2c_read(self, count: int) -> bytes:   # status register: bit 6 = display off
        return bytes([0x40 if not self.on else 0x00] * count)

    def _byte(self, is_data: bool, b: int):
        if is_data:
            self._put(b)
        else:
            self._command(b)

    def _put(self, b: int):
        self.data_bytes += 1
        self.gddram[self.page][self.col] = b
        if self.mode == 2:                         # page mode: the column wraps inside the page
            self.col = (self.col + 1) % self.w
            return
        c0, c1 = self.col_range
        p0, p1 = self.page_range
        if self.mode == 0:
            self.col += 1
            if self.col > c1:
                self.col = c0
                self.page = p0 if self.page >= p1 else self.page + 1
        else:
            self.page += 1
            if self.page > p1:
                self.page = p0
                self.col = c0 if self.col >= c1 else self.col + 1

    def _command(self, b: int):
        self.commands += 1
        if self._need:
            self._pending.append(b)
            self._need -= 1
            if not self._need:
                self._apply(self._pending[0], self._pending[1:])
            return
        if b in ARGS:
            self._pending, self._need = [b], ARGS[b]
        else:
            self._apply(b, [])

    def _apply(self, c: int, a: list):
        if c < 0x10:
            self.col = (self.col & 0xF0) | c
        elif c < 0x20:
            self.col = (self.col & 0x0F) | (c & 0x0F) << 4
        elif c == 0x20:
            self.mode = a[0] & 3
        elif c == 0x21:
            self.col_range = (a[0] & 0x7F, a[1] & 0x7F)
            self.col = self.col_range[0]
        elif c == 0x22:
            self.page_range = (a[0] & 7, a[1] & 7)
            self.page = self.page_range[0]
        elif c == 0x81:
            self.contrast = a[0]
        elif c == 0xA0 or c == 0xA1:
            self.remap = c == 0xA1
        elif c == 0xA4 or c == 0xA5:
            self.all_on = c == 0xA5
        elif c == 0xA6 or c == 0xA7:
            self.inverse = c == 0xA7
        elif c == 0xA8:
            self.mux = (a[0] & 0x3F) + 1
        elif c == 0xAE or c == 0xAF:
            self.on = c == 0xAF
        elif 0xB0 <= c <= 0xB7:
            self.page = c & 7
        elif c == 0xC0 or c == 0xC8:
            self.flip = c == 0xC8
        # 0x40..0x7F start line, D3 offset, D5, D9, DA, DB, 8D: accepted, no visible effect here

    # --- what the glass shows ---
    def draws(self):
        """Rows are lit in turn: at a moment lit / rows segments draw. The charge pump doubles the voltage, so it takes at least twice the current."""
        if not self.on:
            return [("off", self.ua("off"), None)]
        if self.commands + self.data_bytes != self._lit_at:   # counting the pixels takes long: once a change
            self._lit_at, self._lit = self.commands + self.data_bytes, self.lit()
        panel = self._lit / self.mux * self.ua("segment") * self.contrast / 255
        return [("on", self.ua("logic") + 2 * (self.ua("driver") + panel), None)]

    def pixels(self) -> list:
        """Rows of 0/1 (1 = lit) for the visible height, as seen on the panel."""
        h, rows = self.mux, []
        for y in range(h):
            yy = y if self.flip else (h - 1 - y)
            row = []
            for x in range(self.w):
                xx = x if self.remap else (self.w - 1 - x)
                v = self.gddram[yy // 8][xx] >> (yy % 8) & 1
                v = 1 if self.all_on else v
                row.append(v ^ 1 if self.inverse else v)
            rows.append(row)
        return rows if self.on else [[0] * self.w for _ in range(h)]

    def lit(self, region=None) -> int:
        rows = self.pixels()
        if region:
            x, y, w, h = region
            rows = [r[x:x + w] for r in rows[y:y + h]]
        return sum(map(sum, rows))

    def bitmap_sha256(self) -> str:
        bits = "".join("".join(map(str, r)) for r in self.pixels())
        return hashlib.sha256(bits.encode()).hexdigest()

    def png(self, path: Path, scale: int = 4):
        rows = self.pixels()
        on = 40 + (self.contrast * 215) // 255        # contrast as brightness of a lit pixel
        raw = bytearray()
        for r in rows:
            line = bytearray()
            for v in r:
                line += bytes([on if v else 8]) * scale
            raw += (b"\x00" + bytes(line)) * scale

        def chunk(t, d):
            c = struct.pack(">I", len(d)) + t + d
            return c + struct.pack(">I", zlib.crc32(t + d))
        Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w * scale, len(rows) * scale, 8, 0, 0, 0, 0))
                               + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))
