# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""HX711 behaviour (Avia Semiconductor HX711 datasheet) with a load cell on channel A.

Full-scale differential input is +-0.5 x AVDD / gain and the output is 24-bit two's complement, so an input of
V reads V / (0.5 x AVDD / gain) x 2^23. A load cell excited from AVDD gives V = S mV/V x 1e-3 x AVDD x load /
capacity, so AVDD cancels: code = S x 1e-3 x (load / capacity) x 2 x gain x 2^23, clamped to 800000h..7FFFFFh.
Channel B (gain 32) reads channel_b_mv_v the same way. Defaults: a 5 kg cell of 1.0 mV/V, unloaded, 10
samples/s (RATE low; 80 with RATE high). The engine plays the protocol (hw/gpio/esp32_gpio.c, hx_edge).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

GAINS = (128, 32, 64)   # 25, 26, 27 pulses: channel A 128, channel B 32, channel A 64
SETTLE_PERIODS = 4      # output settling: 400 ms at 10 Hz, 50 ms at 80 Hz


def code(mv_v: float, gain: int) -> int:
    c = round(mv_v * 1e-3 * 2 * gain * 2 ** 23)
    return max(-2 ** 23, min(2 ** 23 - 1, c))


class Hx711(RegisterDevice):
    def current_inputs(self) -> dict:
        return {"load_kg": 0.0, "capacity_kg": 5.0, "sensitivity_mv_v": 1.0, "channel_b_mv_v": 0.0,
                "rate_hz": 10.0} | self.inputs

    def codes(self) -> list[int]:
        """Signed codes for channel A gain 128, channel B gain 32, channel A gain 64."""
        i = self.current_inputs()
        a = i["sensitivity_mv_v"] * i["load_kg"] / i["capacity_kg"]
        return [code(a, 128), code(i["channel_b_mv_v"], 32), code(a, 64)]

    def hx711(self) -> dict:
        rate = 80.0 if self.current_inputs()["rate_hz"] >= 45 else 10.0   # RATE pin: 10 or 80 samples/s
        period = round(1e9 / rate)
        return {"period_ns": period, "settle_ns": SETTLE_PERIODS * period,
                "codes": [c & 0xFFFFFF for c in self.codes()]}
