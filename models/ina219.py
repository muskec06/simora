"""INA219 behaviour (TI SBOS448G).

Registers (16 bit, big endian, pointer byte first): 0 configuration (reset 0x399F; bit 15 resets the chip),
1 shunt voltage (10 uV per digit, signed), 2 bus voltage (bits 15:3 in 4 mV steps, bit 1 CNVR conversion ready,
bit 0 OVF), 3 power, 4 current, 5 calibration. Current = shunt * calibration / 4096 and power = current * bus
register / 5000 (datasheet equations 3 and 4); both read 0 until the calibration register is written. The
shunt register clips at the PGA range (config bits 12:11: 40, 80, 160, 320 mV). Conversion time and the
averaging modes are NOT modelled: every read sees the current input.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


class Ina219(RegisterDevice):
    def on_reset(self):
        self.r = [0x399F, 0, 0, 0, 0, 0]
        self.ptr = 0
        self._ri = 0
        self._cur = 0

    def _shunt(self) -> int:
        pga = self.r[0] >> 11 & 3
        lim = 40 << pga
        mv = max(-lim, min(lim, self.inputs.get("shunt_mv", 0.0)))
        return round(mv * 100) & 0xFFFF   # 10 uV per digit

    def _bus(self) -> int:
        return (round(self.inputs.get("bus_v", 0.0) / 0.004) << 3 & 0xFFF8) | 0x2

    def _value(self, reg: int) -> int:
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
            if self.ptr == 0 and v & 0x8000:
                self.r[0] = 0x399F
            else:
                self.r[self.ptr] = v

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next write."""
        out = bytearray()
        for _ in range(count):
            if self._ri == 0:
                self._cur = self._value(self.ptr)
            out.append(self._cur >> (8 if self._ri == 0 else 0) & 0xFF)
            self._ri = (self._ri + 1) % 2
        return bytes(out)
