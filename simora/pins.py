# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Pin names in scenarios: STM32 boards on Renode use PA0..PH15, the SAM D21 PA0..PB31, ESP32 on QEMU uses GPIO0..GPIO39 (the S3 GPIO0..GPIO48),
ESP32 family on esp-emu: the pads the chip has (engines/espemu.py GPIOS), nRF52840 on Renode P0.00..P1.15."""
import re

STM32 = re.compile(r"^P([A-H])([0-9]|1[0-5])$")
SAMD21 = re.compile(r"^P([AB])(1[6-9]|2[0-9]|3[01])$")   # its ports have 32 pins
IMXRT = re.compile(r"^GPIO([1-9]|10)_IO(0?[0-9]|[12][0-9]|3[01])$")   # i.MX RT: GPIO5_IO00
ESP32 = re.compile(r"^GPIO([0-9]|[1-3][0-9]|4[0-8])$")   # the S3 has GPIO0..GPIO48


NRF52 = re.compile(r"^P(?:(0)\.(0?[0-9]|[12][0-9]|3[01])|(1)\.(0?[0-9]|1[0-5]))$")   # nRF52840: P0.13, P1.02


def parse(name: str, engine: str):
    """('C', 13) for PC13 on renode, 13 for GPIO13 on qemu; None when the name does not fit the engine."""
    if engine == "renode":
        m = STM32.match(name) or SAMD21.match(name)
        if m:
            return (m.group(1), int(m.group(2)))
        m = NRF52.match(name)
        if m:
            return ("nrf" + (m.group(1) or m.group(3)), int(m.group(2) or m.group(4)))
        m = IMXRT.match(name)
        return ("rt" + m.group(1), int(m.group(2))) if m else None
    if engine == "qemu":
        m = ESP32.match(name)
        return int(m.group(1)) if m else None
    if engine == "esp-emu":
        m = ESP32.match(name)
        return int(m.group(1)) if m and int(m.group(1)) <= 48 else None
    return None


def fits(name: str, board: dict) -> bool:
    """parse(), and only the ESP32-S3 has a GPIO40 or higher; on esp-emu a pad the chip has."""
    n = parse(name, board.get("engine"))
    if board.get("engine") == "esp-emu":
        from .engines.espemu import GPIOS
        return n in GPIOS.get(board.get("machine"), ())
    if board.get("engine") == "renode" and (sam := str(board.get("platform", "")).startswith("samd21:")) | bool(SAMD21.match(name)):
        from .samd21 import table
        return sam and name in table()
    return n is not None and not (board.get("engine") == "qemu" and n >= 40 and board.get("machine", "esp32") != "esp32s3")


def example(engine: str) -> str:
    return {"renode": "PA0..PH15, SAM D21 to PB31, GPIO1_IO00..GPIO5_IO31, P0.00..P1.15", "qemu": "GPIO0..GPIO39, S3 to GPIO48", "esp-emu": "GPIO0..GPIO30, C5 to GPIO28"}.get(engine, "?")
