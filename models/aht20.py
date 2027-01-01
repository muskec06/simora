# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""AHT20 behaviour (Aosong AHT20 V1.0).

Status byte: bit 7 busy, bit 3 calibration enabled (clear at power-up, set by the initialise command BEh 08h 00h). A trigger (ACh 33h 00h)
latches the inputs; the next read returns seven bytes: status, humidity (20 bit), humidity low nibble with
temperature high nibble, temperature (remaining 16 bit), CRC-8 (polynomial 0x31, init FFh) over the first six.
RH = S_RH / 2^20 * 100 and T = S_T / 2^20 * 200 - 50. Without a pending trigger a read returns the status byte.
The soft reset (BAh) clears the calibration bit.
Strict timing (the default): a measurement takes 80 ms (the datasheet's wait after the trigger); a read before
that shows busy and the previous measurement, and the new one stays pending.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


def crc8(data: bytes) -> int:
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc << 1 ^ 0x31) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
    return crc


class Aht20(RegisterDevice):
    DEFAULTS = {"temperature_c": 25.0, "humidity_pct": 50.0}

    def on_reset(self):
        self.calibrated = True    # from the factory: a part that is switched on says 18h
        self.pending = False
        self.frame = b""
        self.old = bytes(7)
        self.ready_at = 0.0
        self._ri = 0

    def _status(self) -> int:
        return 0x18 if self.calibrated else 0x00

    def i2c_write(self, data: bytes):
        if not data:
            return
        if data[0] == 0xBA:
            self.on_reset()
        elif data[0] in (0xBE, 0xE1):   # E1h: the initialisation of the AHT10, which older drivers send
            self.calibrated = True
        elif data[0] == 0xAC:
            t = max(-50.0, min(150.0, self.current_inputs()["temperature_c"]))
            h = max(0.0, min(100.0, self.current_inputs()["humidity_pct"]))
            st = min(0xFFFFF, round((t + 50.0) / 200.0 * 1048576))
            sh = min(0xFFFFF, round(h / 100.0 * 1048576))
            body = bytes([self._status(), sh >> 12 & 0xFF, sh >> 4 & 0xFF, (sh & 0x0F) << 4 | st >> 16 & 0x0F,
                          st >> 8 & 0xFF, st & 0xFF])
            if self.frame:
                self.old = self.frame
            self.frame = body + bytes([crc8(body)])
            self.ready_at = self.now + 0.080
            self.pending = True
            self._ri = 0

    def i2c_stop(self):
        if self.pending and self._ri:
            self._ri = 0              # every read begins with the status byte: a driver polls that one alone, then reads the frame

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on through the frame of a trigger."""
        out = bytearray()
        early = self.pending and self.strict and self.now < self.ready_at
        if early and (count == 1 or self.too_early(self.ready_at, "was read", "still gives the result before this one, and its busy bit says so")):   # still measuring: busy, old data
            for i in range(count):
                out.append((self._status() | 0x80) if i == 0 else self.old[i % len(self.old)])
            return bytes(out)
        for _ in range(count):
            if self.pending:
                out.append(self.frame[self._ri])
                self._ri += 1
                if self._ri >= len(self.frame):
                    self.pending, self._ri = False, 0
            else:
                out.append(self._status())
        return bytes(out)
