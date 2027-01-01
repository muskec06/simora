# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""INA226 behaviour (TI SBOS547A).

16-bit registers, big endian, pointer byte first: 00h configuration (reset 4127h; bit 15 resets), 01h shunt
voltage (2.5 uV per digit, signed, clipped at +-81.92 mV), 02h bus voltage (1.25 mV per digit), 03h power, 04h
current, 05h calibration, 06h mask/enable (reset 0), 07h alert limit, FEh manufacturer ID 5449h, FFh die ID 2260h.
Current = shunt * calibration / 2048 and power = current * bus / 20000 (equations 3 and 4), both 0 until the
calibration register is written. Strict timing (the default): after a reset or a configuration write the first
conversion ends after (VBUSCT + VSHCT) * averages (bits 8:6 and 5:3: 140, 204, 332, 588, 1100, 2116, 4156,
8244 us; AVG bits 11:9: 1, 4, 16, 64, 128, 256, 512, 1024); until then shunt, bus, current and power read 0.
Afterwards every read sees the current inputs. The alert pin is NOT modelled. Reads work byte by byte as well as in blocks.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

CT_US = (140, 204, 332, 588, 1100, 2116, 4156, 8244)
AVG = (1, 4, 16, 64, 128, 256, 512, 1024)


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


class Ina226(RegisterDevice):
    DEFAULTS = {"bus_v": 0.0, "shunt_mv": 0.0}

    def on_reset(self):
        self.r = {0: 0x4127, 5: 0, 6: 0, 7: 0}
        self.started = self.now
        self.held = {}      # what the result registers keep until the first conversion of a new configuration ends; nothing yet: 0
        self.ptr = 0
        self._ri = 0
        self._cur = 0

    def _shunt(self) -> int:
        mv = max(-81.92, min(81.92, self.current_inputs()["shunt_mv"]))
        return round(mv * 400) & 0xFFFF   # 2.5 uV per digit

    def _bus(self) -> int:
        return max(0, min(0x7FFF, round(self.current_inputs()["bus_v"] / 0.00125)))

    def draws(self):
        state = "on" if self.r[0] & 3 else "power-down"   # table of the modes: 000 and 100 are power-down
        return [(state, self.ua(state), None)]

    def _conversion_s(self) -> float:
        c = self.r[0]
        return (CT_US[c >> 6 & 7] + CT_US[c >> 3 & 7]) * AVG[c >> 9 & 7] / 1e6

    def _converted(self) -> bool:
        return not self.too_early(self.started + self._conversion_s(), "was read", "still gives the result before this configuration" if self.held else "has not converted yet and gives 0")

    def _value(self, reg: int) -> int:
        if reg in (1, 2, 3, 4) and not self._converted():
            return self.held.get(reg, 0)
        if reg == 1:
            return self._shunt()
        if reg == 2:
            return self._bus()
        if reg == 0xFE:
            return 0x5449
        if reg == 0xFF:
            return 0x2260
        cur = _s16(self._shunt()) * self.r[5] >> 11
        if reg == 4:
            return cur & 0xFFFF
        if reg == 3:
            return (abs(cur) * self._bus() // 20000) & 0xFFFF
        return self.r.get(reg, 0)

    def i2c_write(self, data: bytes):
        if not data:
            return
        self.ptr = data[0]
        self._ri = 0
        if len(data) >= 3 and self.ptr in (0, 5, 6, 7):
            v = data[1] << 8 | data[2]
            if self.ptr == 0 and self.now >= self.started + self._conversion_s():
                self.held = {reg: self._value(reg) for reg in (1, 2, 3, 4)}
            if self.ptr == 0 and v & 0x8000:
                self.r[0], self.held = 0x4127, {}
            else:
                self.r[self.ptr] = v
            if self.ptr == 0:   # a configuration write starts the conversions again
                self.started = self.now

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._value(self.ptr)
            out.append(self._cur >> (8 if self._ri == 0 else 0) & 0xFF)
            self._ri = (self._ri + 1) % 2
        return bytes(out)
