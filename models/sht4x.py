# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SHT4x behaviour (Sensirion SHT4x datasheet v6.6).

8-bit commands: 0xFD measures at high precision, 0xF6 medium, 0xE0 low, 0x89 reads the serial number, 0x94
soft-resets; the heater commands (0x39, 0x32, 0x2F, 0x1E, 0x24, 0x15) answer like a measurement. An answer is
two words, each followed by CRC-8 (polynomial 0x31, init 0xFF): temperature, then humidity.
T = -45 + 175 * S_T / 65535 and RH = -6 + 125 * S_RH / 65535 (cropped to 0..100 %).
Strict timing (the default): a measurement takes its maximum duration (high 8.3 ms, medium 4.5 ms, low 1.6 ms;
heater commands 1.1 s or 0.11 s); a read before that is NACKed at its
address; on an engine that cannot, it gets the previous result (zeros before the first). The heater itself
is not modelled (a heater command measures normally).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

MEASURE = {0xFD, 0xF6, 0xE0, 0x39, 0x32, 0x2F, 0x1E, 0x24, 0x15}
DURATION_S = {0xFD: 0.0083, 0xF6: 0.0045, 0xE0: 0.0016, 0x39: 1.1, 0x2F: 1.1, 0x1E: 1.1, 0x32: 0.11, 0x24: 0.11,
              0x15: 0.11}
TYPICAL_S = {0xFD: 0.0069, 0xF6: 0.0037, 0xE0: 0.0013}   # table 4
SERIAL = 0x0A1B2C3D


def crc8(data: bytes) -> int:
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc << 1 ^ 0x31) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
    return crc


def word(v: int) -> bytes:
    w = bytes([v >> 8 & 0xFF, v & 0xFF])
    return w + bytes([crc8(w)])


class Sht4x(RegisterDevice):
    shot_at = shot_s = 0.0
    DEFAULTS = {"temperature_c": 25.0, "humidity_pct": 50.0}

    def on_reset(self):
        self.frame = self.old = word(0) + word(0)
        self.ready_at = 0.0
        self._ri = 0

    def i2c_write(self, data: bytes):
        if not data:
            return
        cmd = data[0]
        self._ri = 0
        if cmd in MEASURE:
            t = max(-45.0, min(130.0, self.current_inputs()["temperature_c"]))
            h = max(0.0, min(100.0, self.current_inputs()["humidity_pct"]))
            st = round((t + 45.0) * 65535 / 175.0)
            sh = min(65535, max(0, round((h + 6.0) * 65535 / 125.0)))
            self.old, self.frame = self.frame, word(st) + word(sh)
            self.ready_at = self.now + DURATION_S[cmd]
            self.shot_at, self.shot_s = self.now, TYPICAL_S.get(cmd, DURATION_S[cmd])
        elif cmd == 0x89:
            self.frame = word(SERIAL >> 16) + word(SERIAL & 0xFFFF)
        elif cmd == 0x94:
            self.on_reset()

    def draws(self):
        left = self.shot_at + self.shot_s - self.now
        shot = [("heating", None, left) if self.shot_s > 0.05 else ("measuring", self.ua("measuring"), left)] if left > 0 else []
        return shot + [("idle", self.ua("idle"), None)]

    def i2c_read_nack(self) -> bool:   # measuring: the part does not acknowledge its read address
        return self.too_early(self.ready_at, "was read", "does not answer yet (a driver that asks again until it does is right)")

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next command."""
        frame = self.old if self.strict and not self.warn and self.now < self.ready_at else self.frame
        out = bytearray()
        for _ in range(count):
            out.append(frame[self._ri % len(frame)])
            self._ri += 1
        return bytes(out)
