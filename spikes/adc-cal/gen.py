# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes the scenarios of this spike: python3 spikes/adc-cal/gen.py. The levels are inside each attenuation's range on the ESP32-S3."""
from pathlib import Path

HERE = Path(__file__).parent
LOW, HIGH = (0.1, 0.15, 0.2, 0.3), (0.9, 1.2, 1.65, 2.8)   # V at 0, 2.5, 6 and 12 dB


def near(volts: tuple) -> str:   # the calibration gives whole millivolts, 3 either way
    return " ".join("(" + "|".join(str(n) for n in range(round(v * 1000) - 3, round(v * 1000) + 4)) + ")" for v in volts)


def levels(one: tuple, two: tuple) -> str:
    return "{" + ", ".join(f"GPIO{n + i}: {v}" for n, volts in ((1, one), (11, two)) for i, v in enumerate(volts)) + "}"


for twin in (False, True):
    steps = ""
    for at, one, two in ((0, LOW, HIGH), (2, HIGH, LOW)):
        steps += f"  - at: {at}s\n    analog: {levels(one, two)}\n"
        steps += "".join(f"  - expect: {{uart: 'ADC{u} {near(v)} mV', within: 1500ms}}\n" for u, v in ((1, one), (2, two)))
    head = ("# Failing twin of scenario-esp32s3.yaml: a chip without a calibration in its eFuse, must fail at the first reading.\n" if twin else
            "# Phase 38/03: ESP-IDF's ADC calibration on the ESP32-S3, both units at 0, 2.5, 6 and 12 dB. Build first: pio run -e esp32s3\n")
    (HERE / "sim" / f"scenario-esp32s3{'-fail' if twin else ''}.yaml").write_text(
        f"{head}board:\n  name: adc-cal-esp32s3\n  engine: qemu\n  machine: esp32s3\n{'  adc_calibrated: false' + chr(10) if twin else ''}"
        f"firmware: ../.pio/build/esp32s3/firmware.elf\ntimeout: 6s\nsteps:\n{steps}")
