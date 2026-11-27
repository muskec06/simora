"""INA226 behaviour (TI SBOS547A).

16-bit registers, big endian, pointer byte first: 00h configuration (reset 4127h; bit 15 resets), 01h shunt
voltage (2.5 uV per digit, signed, clipped at +-81.92 mV), 02h bus voltage (1.25 mV per digit), 03h power, 04h
current, 05h calibration, 06h mask/enable (reset 0), 07h alert limit, FEh manufacturer ID 5449h, FFh die ID 2260h.
Current = shunt * calibration / 2048 and power = current * bus / 20000 (equations 3 and 4), both 0 until the
calibration register is written. Conversion times, averaging and the alert pin are NOT modelled: every read sees
the current inputs. Reads work byte by byte as well as in blocks.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


class Ina226(RegisterDevice):
    def on_reset(self):
        self.r = {0: 0x4127, 5: 0, 6: 0, 7: 0}
        self.ptr = 0
        self._ri = 0
        self._cur = 0

    def _shunt(self) -> int:
        mv = max(-81.92, min(81.92, self.inputs.get("shunt_mv", 0.0)))
        return round(mv * 400) & 0xFFFF   # 2.5 uV per digit

    def _bus(self) -> int:
        return max(0, min(0x7FFF, round(self.inputs.get("bus_v", 0.0) / 0.00125)))

    def _value(self, reg: int) -> int:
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
            if self.ptr == 0 and v & 0x8000:
                self.r[0] = 0x4127
            else:
                self.r[self.ptr] = v

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._value(self.ptr)
            out.append(self._cur >> (8 if self._ri == 0 else 0) & 0xFF)
            self._ri = (self._ri + 1) % 2
        return bytes(out)
