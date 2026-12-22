# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""HX711 model. Expected codes from the datasheet: full scale +-0.5 AVDD / gain, 24-bit two's complement
(800000h..7FFFFFh); a load cell of S mV/V excited from AVDD gives S x 1e-3 x AVDD x load / capacity."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models"))
from hx711 import Hx711  # noqa: E402


def make(**inputs):
    m = Hx711(yaml.safe_load((ROOT / "models" / "hx711.yaml").read_text()))
    for k, v in inputs.items():
        m.set_input(k, v)
    return m


def test_codes_per_gain_and_two_complement():
    m = make(load_kg=2.5)   # half of a 5 kg, 1.0 mV/V cell: 0.5 mV/V
    assert m.codes() == [round(0.5e-3 * 2 * 128 * 2 ** 23), 0, round(0.5e-3 * 2 * 64 * 2 ** 23)] == [1073742, 0, 536871]
    neg = make(load_kg=-0.4).hx711()["codes"][0]
    assert neg == (-171799) & 0xFFFFFF and neg >> 23 == 1   # sign bit set


def test_clamps_to_full_scale_and_channel_b():
    over = make(load_kg=50, capacity_kg=1, sensitivity_mv_v=5).codes()
    assert over[0] == 2 ** 23 - 1 and over[2] == 2 ** 23 - 1
    assert make(channel_b_mv_v=-1.0).codes()[1] == round(-1e-3 * 2 * 32 * 2 ** 23)


def test_rate_and_settling():
    assert make().hx711()["period_ns"] == 100_000_000 and make().hx711()["settle_ns"] == 400_000_000
    fast = make(rate_hz=80).hx711()
    assert fast["period_ns"] == 12_500_000 and fast["settle_ns"] == 50_000_000
