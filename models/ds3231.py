# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""DS3231 behaviour (DS3231 datasheet).

The time registers are BCD (hours in 24 h mode; bit 6 set = 12 h mode with AM/PM in bit 5), the century bit 7 of
the month register. The clock starts at 2000-01-01 00:00:00 with OSF set (status 0x0F = 0x88) and runs with the
scenario's virtual time, in whole seconds, from the moment the time was last written; clearing OSF is the
driver's job. Temperature reads the `temperature_c` input in 0.25 degree steps. Alarms are stored but never
fire, the square-wave and 32 kHz outputs, the aging offset and the temperature conversion delay are NOT
modelled.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


def _bcd(v: int) -> int:
    return (v // 10) << 4 | v % 10


def _bin(v: int) -> int:
    return (v >> 4) * 10 + (v & 0x0F)


class Ds3231(RegisterDevice):
    DEFAULTS = {"temperature_c": 25.0}

    KEEPS = ("base", "base_now", "dow", "regs")   # its battery

    def on_reset(self):
        self.base = datetime(2000, 1, 1)
        self.base_now = self.now
        self.dow = 6                        # Saturday, 1 = Sunday .. 7 = Saturday

    def _current(self) -> datetime:
        return self.base + timedelta(seconds=int(self.now - self.base_now))

    def _load(self, t: datetime):
        r = self.regs
        r[0], r[1], r[2] = _bcd(t.second), _bcd(t.minute), _bcd(t.hour)
        days = (t.date() - self.base.date()).days
        r[3] = (self.dow - 1 + days) % 7 + 1      # the driver's own weekday numbering, advanced by whole days
        r[4] = _bcd(t.day)
        r[5] = _bcd(t.month) | (0x80 if t.year >= 2100 else 0)
        r[6] = _bcd(t.year % 100)

    def _elapsed(self) -> int:
        return int(self.now - self.base_now)

    def on_read(self, addr):
        if addr <= 6 and addr == self.read_start:      # a new read of the time: refresh all seven registers
            self._load(self._current())
        if addr in (0x11, 0x12):
            t = self.current_inputs()["temperature_c"]
            q = round(t * 4)
            return (q >> 2) & 0xFF if addr == 0x11 else (q & 3) << 6
        return self.regs[addr]

    def on_write(self, addr, value):
        if addr <= 6:
            r = self.regs
            try:
                hour = _bin(r[2] & 0x1F) % 12 + (12 if r[2] & 0x20 else 0) if r[2] & 0x40 else _bin(r[2] & 0x3F)
                year = 2000 + (100 if r[5] & 0x80 else 0) + _bin(r[6])
                t = datetime(year, _bin(r[5] & 0x1F), _bin(r[4] & 0x3F), hour, _bin(r[1] & 0x7F), _bin(r[0] & 0x7F))
            except ValueError:
                return                       # a half-written date: the last byte of the burst completes it
            self.base, self.base_now = t, self.now
            self.dow = r[3] & 7 or 1
