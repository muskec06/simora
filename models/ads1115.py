# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""ADS1115 behaviour (TI SBAS444).

Four 16-bit registers behind a pointer byte (0 conversion, 1 config, 2 Lo_thresh, 3 Hi_thresh), big endian.
Config: OS bit 15 (write 1 in power-down to start a single conversion; reads 0 while converting, 1 when
idle), MUX 14:12 (0..3 differential AIN0-AIN1, AIN0-AIN3, AIN1-AIN3, AIN2-AIN3; 4..7 single-ended AINx-GND),
PGA 11:9 (full scale 6.144, 4.096, 2.048, 1.024, 0.512, 0.256 V, the last three codes all 0.256 V), MODE bit 8
(1 single shot, 0 continuous). The conversion register holds the input divided by the full scale times
32768, clipped to int16; single-shot results are latched when the conversion is started, continuous ones follow
the input. Strict timing (the default): a single conversion takes 1 / DR (DR bits 7:5: 8 .. 860 SPS); until
then OS reads 0 and the conversion register keeps the previous result. Lenient: the first read of the config
register after the start shows OS = 0, the next one 1, so a driver still has to poll. The comparator and the ALERT pin
are not modelled (the threshold registers keep what is written).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

FS_MV = (6144.0, 4096.0, 2048.0, 1024.0, 512.0, 256.0, 256.0, 256.0)
SPS = (8, 16, 32, 64, 128, 250, 475, 860)


class Ads1115(RegisterDevice):
    DEFAULTS = {"ain0_mv": 0.0, "ain1_mv": 0.0, "ain2_mv": 0.0, "ain3_mv": 0.0}

    def on_reset(self):
        self.r = [0x0000, 0x8583, 0x8000, 0x7FFF]
        self.ptr = 0
        self._busy = 0
        self._latched = 0
        self.ready_at = 0.0
        self._ri = 0
        self._cur = 0

    def _input_mv(self, mux: int) -> float:
        a = [self.current_inputs()[f"ain{i}_mv"] for i in range(4)]
        diff = ((0, 1), (0, 3), (1, 3), (2, 3))
        if mux < 4:
            return a[diff[mux][0]] - a[diff[mux][1]]
        return a[mux - 4]

    def _convert(self) -> int:
        cfg = self.r[1]
        mv = self._input_mv(cfg >> 12 & 7)
        raw = round(mv / FS_MV[cfg >> 9 & 7] * 32768)
        return max(-32768, min(32767, raw)) & 0xFFFF

    def draws(self):
        on, left = ("converting", self.ua("converting")), self.ready_at - self.now
        if not self.r[1] & 0x0100:   # continuous mode
            return [(*on, None)]
        return ([(*on, left)] if left > 0 else []) + [("power-down", self.ua("power-down"), None)]

    def on_input(self, name, value):
        pass

    def i2c_write(self, data: bytes):
        if not data:
            return
        self.ptr = data[0] & 3
        self._ri = 0
        if len(data) >= 3:
            v = data[1] << 8 | data[2]
            if self.ptr == 1:
                start = bool(v & 0x8000)
                self.r[1] = (v & 0x7FFF) | 0x8000   # OS reads back 1 (idle) until a conversion runs
                if start and v & 0x0100:           # single shot
                    self._latched = self._convert()
                    self.ready_at = self.now + 1.0 / SPS[v >> 5 & 7]
                    if not self.strict:
                        self.r[0] = self._latched
                    self._busy = 1
            elif self.ptr in (2, 3):
                self.r[self.ptr] = v

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next write."""
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                if self.ptr == 0 and not self.r[1] & 0x0100:   # continuous mode follows the input
                    self.r[0] = self._convert()
                if self.strict and self._busy and (self.now >= self.ready_at or self.warn and self.ptr == 0
                                                   and not self.too_early(self.ready_at, "had its result read", "still gives the result before this one")):   # the conversion ended
                    self.r[0], self._busy = self._latched, 0
                self._cur = self.r[self.ptr]
                if self.ptr == 1 and self._busy:               # still converting
                    self._cur &= 0x7FFF
                    if not self.strict:
                        self._busy = 0
            out.append(self._cur >> (8 if self._ri % 2 == 0 else 0) & 0xFF)
            self._ri += 1
            if self._ri == 2:
                self._ri = 0
        return bytes(out)
