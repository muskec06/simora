# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SCD40/SCD41 behaviour (Sensirion SCD4x datasheet v1.6, sections 3.5 to 3.9).

16-bit commands, MSB first, every word followed by CRC-8 (polynomial 0x31, init 0xFF). Periodic mode:
0x21B1 starts (first sample 5 s later by the virtual clock, then every 5 s), 0x3F86 stops, 0xE4B8 reads the
data-ready status (bits 10..0 non zero: a sample waits), 0xEC05 reads CO2 [ppm], temperature and humidity
(each as one word; reading clears the ready flag), 0x3682 reads the serial number (three words), 0x36F6
re-initialises. T = -45 + 175 * S_T / 2^16 and RH = 100 * S_RH / 2^16. NOT modelled: low-power periodic mode,
single shot (SCD41), calibration, altitude, pressure, self test and persisting settings; unknown commands are
ignored. Inputs: co2_ppm, temperature_c, humidity_pct, latched when a sample becomes ready.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

PERIOD = 5.0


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


class Scd4x(RegisterDevice):
    DEFAULTS = {"co2_ppm": 400.0, "temperature_c": 25.0, "humidity_pct": 50.0}

    def on_reset(self):
        self.running = False
        self.next_at = 0.0
        self.ready = False
        self.sample = (400, 25.0, 50.0)
        self.frame = word(0)
        self.empty = False
        self._ri = 0

    def _tick(self):
        if self.running and not self.ready and self.now >= self.next_at:
            self.ready = True
            self.sample = (self.current_inputs()["co2_ppm"], self.current_inputs()["temperature_c"],
                           self.current_inputs()["humidity_pct"])

    def i2c_write(self, data: bytes):
        if len(data) < 2:
            return
        cmd = data[0] << 8 | data[1]
        self._ri = 0
        self._tick()
        self.empty = cmd == 0xEC05 and not self.ready
        if self.empty and self.running and not self.too_early(self.next_at, "was read", "has no measurement yet and does not answer (get_data_ready_status tells)"):
            i = self.current_inputs()
            self.sample, self.empty = (i["co2_ppm"], i["temperature_c"], i["humidity_pct"]), False
        if cmd == 0x21B1:
            if not self.running:
                self.running, self.ready = True, False
                self.next_at = self.now + PERIOD
        elif cmd == 0x3F86:
            self.running, self.ready = False, False
        elif cmd == 0xE4B8:
            self.frame = word(0x8006 if self.ready else 0x8000)
        elif cmd == 0xEC05:
            co2, t, h = self.sample
            st = round((max(-45.0, min(130.0, t)) + 45.0) * 65536 / 175.0) & 0xFFFF
            sh = round(max(0.0, min(100.0, h)) * 65536 / 100.0) & 0xFFFF
            self.frame = word(int(max(0, min(65535, co2)))) + word(st) + word(sh)
            self.ready = False
            if self.running:
                while self.next_at <= self.now:
                    self.next_at += PERIOD
        elif cmd == 0x3682:
            self.frame = word(0xF896) + word(0x31A0) + word(0x5C51)
        elif cmd == 0x36F6:
            self.on_reset()

    def i2c_read_nack(self) -> bool:   # read_measurement with an empty buffer: the sensor does not acknowledge (3.6.2)
        return self.strict and self.empty

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next command."""
        out = bytearray()
        for _ in range(count):
            out.append(self.frame[self._ri % len(self.frame)])
            self._ri += 1
        return bytes(out)
