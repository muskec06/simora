# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SHT3x behaviour (Sensirion SHT3x-DIS v7).

16-bit commands, MSB first. Single shot (2400h, 240Bh, 2416h without and 2C06h, 2C0Dh, 2C10h with clock
stretching) latches the inputs and answers the next read with temperature and humidity, each word followed by
CRC-8 (polynomial 0x31, init 0xFF); F32Dh reads the status word, 3041h clears it, 30A2h resets, 3093h breaks.
T = -45 + 175 * S_T / 65535 and RH = 100 * S_RH / 65535. Strict timing (the default): a single shot without clock
stretching takes its maximum duration (high 15.5 ms, medium 6.5 ms, low 4.5 ms); a read before that is NACKed at
its address; on an engine that cannot, it gets the previous frame.
With clock stretching the part holds the bus until the result is ready, so those reads always get it. Periodic
mode (2130h etc.), ART, the heater and the alert pins are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SINGLE_SHOT = {0x2400, 0x240B, 0x2416, 0x2C06, 0x2C0D, 0x2C10}
DURATION_S = {0x2400: 0.0155, 0x240B: 0.0065, 0x2416: 0.0045}   # without clock stretching
TYPICAL_S = {0x00: 0.0125, 0x06: 0.0125, 0x0B: 0.0045, 0x0D: 0.0045, 0x16: 0.0025, 0x10: 0.0025}   # table 4, by the command's low byte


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


class Sht3x(RegisterDevice):
    shot_at = shot_s = 0.0
    DEFAULTS = {"temperature_c": 25.0, "humidity_pct": 50.0}

    def on_reset(self):
        self.frame = self.old = word(0x8010)    # what a status read gives until a measurement was triggered
        self.ready_at = 0.0
        self.status = 0x8010         # heater off, reset detected
        self._ri = 0

    def i2c_write(self, data: bytes):
        if len(data) < 2:
            return
        cmd = data[0] << 8 | data[1]
        self._ri = 0
        if cmd in SINGLE_SHOT:
            t = max(-45.0, min(130.0, self.current_inputs()["temperature_c"]))
            h = max(0.0, min(100.0, self.current_inputs()["humidity_pct"]))
            st = round((t + 45.0) * 65535 / 175.0)
            sh = round(h * 65535 / 100.0)
            self.old, self.frame = self.frame, word(st) + word(sh)
            self.ready_at = self.now + DURATION_S.get(cmd, 0.0)
            self.shot_at, self.shot_s = self.now, TYPICAL_S[cmd & 0xFF]
        elif cmd == 0xF32D:
            self.frame = word(self.status)
        elif cmd == 0x3041:
            self.status &= 0x7FFF
        elif cmd == 0x30A2:
            self.on_reset()

    def draws(self):
        left = self.shot_at + self.shot_s - self.now
        return ([("measuring", self.ua("measuring"), left)] if left > 0 else []) + [("idle", self.ua("idle"), None)]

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
