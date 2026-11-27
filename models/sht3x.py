"""SHT3x behaviour (Sensirion SHT3x-DIS v7).

16-bit commands, MSB first. Single shot (2400h, 240Bh, 2416h without and 2C06h, 2C0Dh, 2C10h with clock
stretching) latches the inputs and answers the next read with temperature and humidity, each word followed by
CRC-8 (polynomial 0x31, init 0xFF); F32Dh reads the status word, 3041h clears it, 30A2h resets, 3093h breaks.
T = -45 + 175 * S_T / 65535 and RH = 100 * S_RH / 65535. The conversion time (up to 15.5 ms) is NOT modelled:
the result is ready at once; periodic mode (2130h etc.), ART, the heater, the alert pins and clock stretching
itself are NOT modelled (a stretching command answers like a plain one).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SINGLE_SHOT = {0x2400, 0x240B, 0x2416, 0x2C06, 0x2C0D, 0x2C10}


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
    def on_reset(self):
        self.frame = word(0x8010)    # what a status read gives until a measurement was triggered
        self.status = 0x8010         # heater off, reset detected
        self._ri = 0

    def i2c_write(self, data: bytes):
        if len(data) < 2:
            return
        cmd = data[0] << 8 | data[1]
        self._ri = 0
        if cmd in SINGLE_SHOT:
            t = max(-45.0, min(130.0, self.inputs.get("temperature_c", 25.0)))
            h = max(0.0, min(100.0, self.inputs.get("humidity_pct", 50.0)))
            st = round((t + 45.0) * 65535 / 175.0)
            sh = round(h * 65535 / 100.0)
            self.frame = word(st) + word(sh)
        elif cmd == 0xF32D:
            self.frame = word(self.status)
        elif cmd == 0x3041:
            self.status &= 0x7FFF
        elif cmd == 0x30A2:
            self.on_reset()

    def i2c_read(self, count: int) -> bytes:
        """The bus may ask for one byte at a time: the byte index runs on until the next command."""
        out = bytearray()
        for _ in range(count):
            out.append(self.frame[self._ri % len(self.frame)])
            self._ri += 1
        return bytes(out)
