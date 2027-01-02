# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""DS18B20 behaviour: the ROM and what a conversion measures; the QEMU GPIO model (hw/gpio/esp32_gpio.c, ow_edge)
runs the 1-Wire slots and commands in virtual time.

ROM (datasheet, 64-bit lasered ROM code): family code 28h, a 48-bit serial (any value; the model uses its own
fixed one), CRC-8 of the first seven bytes (x^8 + x^5 + x^4 + 1). Temperature: signed 16-bit in 1/16 C;
the scratchpad shows 85 C until the first conversion. TH and TL power up from EEPROM, whose factory contents the
datasheet does not give: the model starts them at 0. Configuration: 7Fh (12 bits) at power-up.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SERIAL = bytes([0x5A, 0x1C, 0x4E, 0x00, 0x00, 0x00])   # the model's own serial number, LSB first


def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        for _ in range(8):
            mix = (crc ^ b) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            b >>= 1
    return crc


class Ds18b20(RegisterDevice):
    def current_inputs(self) -> dict:
        return {"temperature_c": 25.0} | self.inputs

    def rom(self) -> bytes:
        r = bytes([0x28]) + SERIAL
        return r + bytes([crc8(r)])

    def onewire(self) -> dict:
        t = max(-55.0, min(125.0, self.current_inputs()["temperature_c"]))
        return {"rom": self.rom(), "temp16": round(t * 16), "th": 0, "tl": 0, "cfg": 0x7F, "strict": self.strict and not self.warn}
