# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SPI TFT controllers with the MIPI DCS command set: Sitronix ST7789V and Ilitek ILI9341 (both 240 x 320 RAM).

Each byte arrives with the D/C pin (dc_pin in the board part): low = command, high = parameter or pixel data.
Commands (both datasheets): 01h software reset, 10h/11h sleep in/out, 20h/21h inversion off/on, 28h/29h display
off/on, 2Ah column address set and 2Bh row address set (start, end; 2 bytes each, MSB first), 2Ch memory write,
3Ch memory write continue, 36h memory access control (MY bit 7, MX bit 6, MV bit 5 exchange rows and columns,
bit 3 BGR), 3Ah pixel format (55h 16-bit RGB565, 66h 18-bit, 3 bytes a pixel). Pixels fill the column/row
window column first and wrap to its start. After reset the display is off and asleep with RAM content undefined
(black here). The visible panel is the top-left `width` x `height` of the RAM in the panel's own orientation.
Timing (both datasheets, SWRESET 01h, SLPOUT 11h and SLPIN 10h restrictions), when strict: after 01h no command
for 5 ms and no 11h for 120 ms (the ILI9341 asks for that only after a reset of an awake panel); after 11h no command for 5 ms; 10h and 11h at least 120 ms apart. The real
controller ignores such commands (or does not complete them); the model drops them with their parameters and
counts them in `dropped` (the report's timing_violations). Times come from the engine's SPI time stamps (QEMU).
Not modelled: the RST pin, gamma, tearing effect, partial and idle modes, scrolling, reads.
"""
import hashlib
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

RAM_W, RAM_H = 240, 320
PARAMS = {0x2A: 4, 0x2B: 4, 0x36: 1, 0x3A: 1}


class DcsTft(RegisterDevice):
    dc = 1
    dc_pin = None

    def on_reset(self):
        d = self.spec.get("display", {})
        self.w, self.mux = d.get("width", RAM_W), d.get("height", RAM_H)
        self.ram = bytearray(RAM_W * RAM_H * 3)        # RGB888, black
        self.cmd, self.args = None, bytearray()
        self.sleep, self.on, self.inverted = True, False, False
        self.madctl, self.bpp = 0, 2
        self.x0, self.x1, self.y0, self.y1 = 0, RAM_W - 1, 0, RAM_H - 1
        self.x = self.y = 0
        self.pix = bytearray()
        self.writes = 0          # changes the picture (live sessions send a new frame)

    # --- SPI ---
    def spi_select(self):
        pass

    def spi_deselect(self):
        pass

    def spi_exchange(self, b: int) -> int:
        if self.dc == 0:
            self._command(b)
        else:
            self._data(b)
        return 0xFF

    def _too_early(self, c: int) -> bool:
        until = [getattr(self, "quiet_until", -1.0)]
        if c == 0x11:
            until.append(getattr(self, "slpout_after", -1.0))
        if c in (0x10, 0x11):
            until.append(getattr(self, "sleep_change_after", -1.0))
        return self.too_early(max(until), f"got the command {c:02X}h", "may ignore it, and the screen stays dark")

    def _command(self, c: int):
        if self._too_early(c):
            self.dropped = getattr(self, "dropped", 0) + 1
            self.cmd, self.args, self.pix = None, bytearray(), bytearray()   # its parameters go with it
            return
        self.cmd, self.args, self.pix = c, bytearray(), bytearray()
        if c == 0x01:
            dc_pin, dropped, awake = self.dc_pin, getattr(self, "dropped", 0), not self.sleep
            self.reset()
            self.dc_pin, self.dc, self.dropped = dc_pin, 0, dropped
            self.quiet_until, self.slpout_after = self.now + 0.005, self.now + (0.120 if awake else self.spec.get("display", {}).get("sleep_out_after_reset_s", 0.120))
            self.sleep_change_after = -1.0
        elif c in (0x10, 0x11):
            if self.sleep != (c == 0x10):
                self.sleep_change_after = self.now + 0.120
            self.sleep = c == 0x10
            if c == 0x11:
                self.quiet_until = self.now + 0.005
        elif c in (0x20, 0x21):
            self.inverted = c == 0x21
            self.writes += 1
        elif c in (0x28, 0x29):
            self.on = c == 0x29
            self.writes += 1
        elif c == 0x2C:
            self.x, self.y = self.x0, self.y0

    def _data(self, b: int):
        c = self.cmd
        if c in PARAMS:
            self.args.append(b)
            if len(self.args) == PARAMS[c]:
                a = self.args
                if c == 0x2A:
                    self.x0, self.x1 = a[0] << 8 | a[1], a[2] << 8 | a[3]
                elif c == 0x2B:
                    self.y0, self.y1 = a[0] << 8 | a[1], a[2] << 8 | a[3]
                elif c == 0x36:
                    self.madctl = a[0]
                elif c == 0x3A:
                    self.bpp = 3 if (a[0] & 0x07) == 0x06 else 2
                self.cmd = None
        elif c in (0x2C, 0x3C):
            self.pix.append(b)
            if len(self.pix) == self.bpp:
                self._pixel(bytes(self.pix))
                self.pix = bytearray()

    def _pixel(self, p: bytes):
        if self.bpp == 2:
            v = p[0] << 8 | p[1]
            r, g, b = (v >> 11) << 3, ((v >> 5) & 0x3F) << 2, (v & 0x1F) << 3
        else:
            r, g, b = p[0] & 0xFC, p[1] & 0xFC, p[2] & 0xFC
        if bool(self.madctl & 0x08) != bool(self.spec.get("display", {}).get("panel_bgr")):
            r, b = b, r                                # the BGR bit must match how the panel is wired
        x, y = self.x, self.y
        if self.madctl & 0x20:                         # MV: rows and columns exchanged
            x, y = y, x
        if self.madctl & 0x40:
            x = RAM_W - 1 - x
        if self.madctl & 0x80:
            y = RAM_H - 1 - y
        if 0 <= x < RAM_W and 0 <= y < RAM_H:
            i = (y * RAM_W + x) * 3
            self.ram[i:i + 3] = bytes((r, g, b))
            self.writes += 1
        self.x += 1
        if self.x > self.x1:
            self.x = self.x0
            self.y += 1
            if self.y > self.y1:
                self.y = self.y0

    # --- what the panel shows ---
    def rgb_rows(self) -> list:
        if not self.on or self.sleep:
            return [bytes(self.w * 3)] * self.mux
        rows = [bytes(self.ram[(y * RAM_W) * 3:(y * RAM_W + self.w) * 3]) for y in range(self.mux)]
        if self.spec.get("display", {}).get("panel_mirrored"):   # the glass runs from right to left
            rows = [b"".join(r[i:i + 3] for i in range(len(r) - 3, -1, -3)) for r in rows]
        # an IPS panel (display.panel_inverted) shows true colours with inversion on, a TN panel with it off
        flip = self.inverted != bool(self.spec.get("display", {}).get("panel_inverted"))
        return [bytes(255 - v for v in r) for r in rows] if flip else rows

    def lit(self, region=None) -> int:
        rows = self.rgb_rows()
        if region:
            x, y, w, h = region
            rows = [r[x * 3:(x + w) * 3] for r in rows[y:y + h]]
        return sum(1 for r in rows for i in range(0, len(r), 3) if r[i] | r[i + 1] | r[i + 2])

    def bitmap_sha256(self) -> str:
        return hashlib.sha256(b"".join(self.rgb_rows())).hexdigest()

    def png_bytes(self, scale: int = 1) -> bytes:
        raw = bytearray()
        for r in self.rgb_rows():
            line = r if scale == 1 else b"".join(r[i:i + 3] * scale for i in range(0, len(r), 3))
            raw += (b"\x00" + line) * scale

        def chunk(t, d):
            c = struct.pack(">I", len(d)) + t + d
            return c + struct.pack(">I", zlib.crc32(t + d))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w * scale, self.mux * scale, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))

    def png(self, path: Path, scale: int = 2):
        Path(path).write_bytes(self.png_bytes(scale))


class St7789(DcsTft):
    pass


class Ili9341(DcsTft):
    pass
