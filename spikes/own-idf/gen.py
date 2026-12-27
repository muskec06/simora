# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes the scenarios of this spike: python3 spikes/own-idf/gen.py. The pins are those of src/main.c."""
from pathlib import Path

HERE = Path(__file__).parent
C = dict(sda=4, scl=5, sck=6, mosi=7, miso=2, cs=10, a=3, b=1, wave=0)
CHIPS = {"esp32": ("qemu", dict(sda=21, scl=22, sck=18, mosi=23, miso=19, cs=5, a=34, b=35, wave=25), "i2c"),
         "esp32s3": ("qemu", dict(sda=8, scl=9, sck=12, mosi=11, miso=13, cs=10, a=1, b=2, wave=21), "spi"),
         "esp32c3": ("qemu", C, "adc"), "esp32c5": ("esp-emu", C, "uart"), "esp32c6": ("esp-emu", C, "spi")}
TWIN = {"i2c": "the EEPROM answers at 0x51, the firmware asks 0x50", "spi": "the flash hangs on another chip select",
        "uart": "another text arrives than the firmware waits for", "adc": "the pin has 1.5 V"}
A, B = 1.0, 2.0   # V


def near(mv: int) -> str:   # the driver's calibration gives whole millivolts, 3 either way
    return "(" + "|".join(str(n) for n in range(mv - 3, mv + 4)) + ")"


def adc(chip: str) -> str:
    if chip == "esp32s3":   # no calibration in its eFuse here: the raw code, 4095 at the 3100 mV of ESP-IDF's guide for 12 dB
        return " ".join(str(int(v * 1000 * 4095 / 3100)) for v in (A, B)) + " raw, -1 -1 mV"
    return rf"\d+ \d+ raw, {near(int(A * 1000))} {near(int(B * 1000))} mV"


for chip, (engine, p, fault) in CHIPS.items():
    for twin in (False, True):
        bad = fault if twin else ""
        row = lambda bus, how, says=r"ok\b": f"  - expect: {{uart: '{bus} {how} {says}', within: 2s, new: false}}\n"   # noqa: E731
        steps = "".join(row(b, h) for b, h in (("I2C", "POLL"), ("I2C", "IT"), ("SPI", "POLL"), ("SPI", "IT"), ("SPI", "DMA")))
        for how, text in (("POLL", "polled__"), ("IT", "by_intr_")):
            steps += (f"  - expect: {{uart: 'UART {how}\\?', within: 1s, new: false}}\n  - send: {{serial: '{'anything' if bad == 'uart' else text}'}}\n"
                      f"  - expect: {{uart: '{text}\\b', within: 1s, new: false}}\n" + row("UART", how))
        steps += row("ADC", "POLL", adc(chip)) + row("ADC", "DMA", adc(chip))
        for how, duty in (("POLL", 25), ("IT", 70)):
            steps += row("PWM", how) + f"  - expect: {{pwm: {{pin: GPIO{p['wave']}, duty: [{duty - 1}, {duty + 1}], hz: [990, 1010]}}, within: 300ms}}\n"
        buses = (f"  buses: {{i2c0: {{sda: GPIO{p['sda']}, scl: GPIO{p['scl']}}}, spi2: {{sck: GPIO{p['sck']}, mosi: GPIO{p['mosi']}, miso: GPIO{p['miso']}}}}}\n"
                 if engine == "esp-emu" else "")
        head = (f"# Failing twin of scenario-{chip}.yaml: {TWIN[bad]}, must fail at the first {bad.upper()} row.\n" if twin else
                f"# Phase 31/02b: I2C, SPI, UART, ADC and PWM through ESP-IDF's drivers, without Verino. Build first: pio run -e {chip}\n")
        (HERE / "sim" / f"scenario-{chip}{'-fail' if twin else ''}.yaml").write_text(
            f"{head}board:\n  name: own-idf-{chip}\n  engine: {engine}\n  machine: {chip}\n{buses}"
            f"  parts:\n    - {{name: eeprom, model: eeprom_24lc256, bus: i2c0, address: {'0x51' if bad == 'i2c' else '0x50'}}}\n"
            f"    - {{name: flash, model: w25q32, bus: spi2, cs: GPIO{(4 if chip == 'esp32s3' else 0) if bad == 'spi' else p['cs']}}}\n"
            f"firmware: ../.pio/build/{chip}/firmware.elf\ntimeout: 12s\nsteps:\n"
            f"  - analog: {{GPIO{p['a']}: {1.5 if bad == 'adc' else A}, GPIO{p['b']}: {B}}}\n{steps}")
