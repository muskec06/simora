# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""INA219 behaviour (TI SBOS448G).

Registers (16 bit, big endian, pointer byte first): 0 configuration (reset 0x399F; bit 15 resets the chip),
1 shunt voltage (10 uV per digit, signed), 2 bus voltage (bits 15:3 in 4 mV steps, bit 1 CNVR conversion ready,
bit 0 OVF), 3 power, 4 current, 5 calibration. Current = shunt * calibration / 4096 and power = current * bus
register / 5000 (datasheet equations 3 and 4); both read 0 until the calibration register is written. The
shunt register clips at the PGA range (config bits 12:11: 40, 80, 160, 320 mV). Strict timing (the default):
after a reset or a configuration write the first conversion ends after the bus plus the shunt ADC time (BADC
10:7, SADC 6:3: 9..12 bit 84, 148, 276, 532 us; 2..128 samples 1.06 .. 68.10 ms); until then the shunt, bus,
current and power registers read 0 (CNVR clear). Afterwards every read sees the current input.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

ADC_US = {0: 84, 1: 148, 2: 276, 3: 532, 8: 532, 9: 1060, 10: 2130, 11: 4260, 12: 8510, 13: 17020, 14: 34050,
          15: 68100}   # 4-bit ADC setting -> conversion time (datasheet table 5)


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


class Ina219(RegisterDevice):
    DEFAULTS = {"bus_v": 0.0, "shunt_mv": 0.0}

    def on_reset(self):
        self.r = [0x399F, 0, 0, 0, 0, 0]
        self.started = self.now
        self.held = {}      # what the result registers keep until the first conversion of a new configuration ends; nothing yet: 0
        self.ptr = 0
        self._ri = 0
        self._cur = 0

    def _shunt(self) -> int:
        pga = self.r[0] >> 11 & 3
        lim = 40 << pga
        mv = max(-lim, min(lim, self.current_inputs()["shunt_mv"]))
        return round(mv * 100) & 0xFFFF   # 10 uV per digit

    def _bus(self) -> int:
        return (round(self.current_inputs()["bus_v"] / 0.004) << 3 & 0xFFF8) | 0x2

    def draws(self):
        state = "on" if self.r[0] & 7 else "power-down"
        return [(state, self.ua(state), None)]

    def _conversion_s(self) -> float:
        c = self.r[0]
        return (ADC_US.get(c >> 7 & 0xF, 532) + ADC_US.get(c >> 3 & 0xF, 532)) / 1e6

    def _converted(self) -> bool:
        return not self.too_early(self.started + self._conversion_s(), "was read", "still gives the result before this configuration" if self.held else "has not converted yet and gives 0")

    def _value(self, reg: int) -> int:
        if reg in (1, 2, 3, 4) and not self._converted():
            return self.held.get(reg, 0)
        if reg == 1:
            return self._shunt()
        if reg == 2:
            return self._bus()
        cal = self.r[5]
        cur = _s16(self._shunt()) * cal >> 12
        if reg == 4:
            return cur & 0xFFFF
        if reg == 3:
            return (cur * (self._bus() >> 3) // 5000) & 0xFFFF
        return self.r[reg]

    def i2c_write(self, data: bytes):
        if not data:
            return
        self.ptr = data[0] % 6
        self._ri = 0
        if len(data) >= 3 and self.ptr in (0, 5):
            v = data[1] << 8 | data[2]
            if self.ptr == 0 and self.now >= self.started + self._conversion_s():
                self.held = {reg: self._value(reg) for reg in (1, 2, 3, 4)}
            if self.ptr == 0 and v & 0x8000:
                self.r[0], self.held = 0x399F, {}
            else:
                self.r[self.ptr] = v
            if self.ptr == 0:   # a configuration write starts the conversions again
                self.started = self.now

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next write."""
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._value(self.ptr)
            out.append(self._cur >> (8 if self._ri == 0 else 0) & 0xFF)
            self._ri = (self._ri + 1) % 2
        return bytes(out)
