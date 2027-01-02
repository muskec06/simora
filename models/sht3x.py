# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SHT3x behaviour (Sensirion SHT3x-DIS v7).

16-bit commands, MSB first. Single shot (2400h, 240Bh, 2416h without and 2C06h, 2C0Dh, 2C10h with clock
stretching) latches the inputs and answers the next read with temperature and humidity, each word followed by
CRC-8 (polynomial 0x31, init 0xFF); F32Dh reads the status word, 3041h clears it, 30A2h resets, 3093h breaks.
T = -45 + 175 * S_T / 65535 and RH = 100 * S_RH / 65535. Strict timing (the default): a single shot without clock
stretching takes its maximum duration (high 15.5 ms, medium 6.5 ms, low 4.5 ms); a read before that is NACKed at
its address; on an engine that cannot, it gets the previous frame.
With clock stretching the part holds the bus until the result is ready, so those reads always get it.
Periodic mode (table 9, and ART 2B32h at 4 Hz): the part measures by itself, the first time at once. Fetch Data
(E000h) gives the newest result once; before the first, or again before the next, the read header is NACKed
(section 4.6). 3093h or a reset ends it. The heater and the alert pins are NOT modelled.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SINGLE_SHOT = {0x2400, 0x240B, 0x2416, 0x2C06, 0x2C0D, 0x2C10}
DURATION_S = {0x2400: 0.0155, 0x240B: 0.0065, 0x2416: 0.0045}   # without clock stretching
TYPICAL_S = {0x00: 0.0125, 0x06: 0.0125, 0x0B: 0.0045, 0x0D: 0.0045, 0x16: 0.0025, 0x10: 0.0025}   # table 4, by the command's low byte

# command -> measurements per second, and the single shot of the same repeatability (table 9; ART: its own, taken as high)
PERIODIC = {msb << 8 | lsb: (mps, one) for msb, mps, lows in ((0x20, 0.5, (0x32, 0x24, 0x2F)), (0x21, 1, (0x30, 0x26, 0x2D)), (0x22, 2, (0x36, 0x20, 0x2B)),
                                                               (0x23, 4, (0x34, 0x22, 0x29)), (0x27, 10, (0x37, 0x21, 0x2A)))
            for lsb, one in zip(lows, (0x2400, 0x240B, 0x2416))} | {0x2B32: (4, 0x2400)}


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
        self.periodic = None         # (since, seconds between two, the single shot like it)
        self.fetched = -1            # the last of its results that was read

    def measured(self) -> bytes:
        t = max(-45.0, min(130.0, self.current_inputs()["temperature_c"]))
        h = max(0.0, min(100.0, self.current_inputs()["humidity_pct"]))
        return word(round((t + 45.0) * 65535 / 175.0)) + word(round(h * 65535 / 100.0))

    def i2c_write(self, data: bytes):
        if len(data) < 2:
            return
        cmd = data[0] << 8 | data[1]
        self._ri = 0
        if cmd in SINGLE_SHOT:
            self.periodic = None
            self.old, self.frame = self.frame or self.old, self.measured()
            self.ready_at = self.now + DURATION_S.get(cmd, 0.0)
            self.shot_at, self.shot_s = self.now, TYPICAL_S[cmd & 0xFF]
        elif cmd in PERIODIC:
            mps, one = PERIODIC[cmd]
            self.periodic, self.fetched, self.frame, self.ready_at = (self.now, 1 / mps, one), -1, None, 0.0
        elif cmd == 0xE000 and self.periodic:
            since, every, one = self.periodic
            newest = int((self.now - since - DURATION_S[one]) / every + 1e-9) if self.now - since >= DURATION_S[one] or not self.strict else -1
            self.frame, self.fetched = self.measured() if newest > self.fetched else None, max(newest, self.fetched)
        elif cmd == 0x3093 and self.periodic:
            self.periodic, self.frame = None, None
        elif cmd == 0xF32D:
            self.frame = word(self.status)
        elif cmd == 0x3041:
            self.status &= 0x7FFF
        elif cmd == 0x30A2:
            self.on_reset()

    def draws(self):
        if self.periodic:   # the mean over one period
            _, every, one = self.periodic
            idle, share = self.ua("idle_periodic"), TYPICAL_S[one & 0xFF] / every
            return [("periodic", idle + share * (self.ua("measuring") - idle), None)]
        left = self.shot_at + self.shot_s - self.now
        return ([("measuring", self.ua("measuring"), left)] if left > 0 else []) + [("idle", self.ua("idle"), None)]

    def i2c_read_nack(self) -> bool:   # measuring: the part does not acknowledge its read address
        if self.frame is None:       # nothing new since the last fetch
            return True
        return self.too_early(self.ready_at, "was read", "does not answer yet (a driver that asks again until it does is right)")

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next command."""
        frame = self.old if self.strict and not self.warn and self.now < self.ready_at else self.frame
        if frame is None:
            return b"\xFF" * count   # nobody drives the bus
        out = bytearray()
        for _ in range(count):
            out.append(frame[self._ri % len(frame)])
            self._ri += 1
        return bytes(out)
