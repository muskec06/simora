# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""HC-SR04 behaviour (Elecfreaks HC-SR04 datasheet).

A high trigger of at least 10 us starts a measurement: the module sends an 8-cycle 40 kHz burst (8 x 25 us =
200 us, taken as the delay before echo rises) and raises echo for the time the sound takes there and back:
range = high time x 340 m/s / 2, i.e. 58 us per cm. Distances are clamped to the stated 2-400 cm.
Default while no input is set: 100 cm. The engine plays the pulse (hw/gpio/esp32_gpio.c, echo_check).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

SOUND_M_S = 340.0
BURST_NS = 8 * 25_000


class Hcsr04(RegisterDevice):
    def current_inputs(self) -> dict:
        return {"distance_cm": 100.0} | self.inputs

    def echo(self) -> dict:
        d = max(2.0, min(400.0, self.current_inputs()["distance_cm"])) / 100
        return {"min_high_ns": 10_000, "delay_ns": BURST_NS, "width_ns": round(2 * d / SOUND_M_S * 1e9)}
