# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Simple GPIO parts (S3-04b step 3): pin activity -> state, user action -> level or volts."""
import pytest

from simora import gpioparts as g


def part(t, **params):
    return {"name": "x", "type": t, "pin": "GPIO4", "params": params}


def test_led_levels_follow_active():
    assert g.from_pin(part("led"), 1) == {"on": True}
    assert g.from_pin(part("led", active="low"), 1) == {"on": False}
    assert g.from_pwm(part("led", active="low"), 25, 1000) == {"on": True, "brightness_pct": 75}


def test_servo_angle_from_pulse():
    assert g.from_pwm(part("servo"), 7.5, 50)["angle"] == 0       # 1.5 ms of 20 ms
    assert g.from_pwm(part("servo"), 5.0, 50)["angle"] == -90     # 1 ms
    assert g.from_pwm(part("servo"), 10.0, 50)["angle"] == 90     # 2 ms
    assert g.from_pwm(part("servo"), 12.5, 50)["angle"] == 90     # 2.5 ms clamps


def test_buzzer_tone():
    assert g.from_pwm(part("buzzer"), 50, 2000) == {"on": True, "hz": 2000}


def test_inputs():
    assert g.to_pin(part("button"), 1) == ("drive", 0)            # to GND: pressed reads low
    assert g.to_pin(part("button", active="high"), 1) == ("drive", 1)
    assert g.to_pin(part("pir"), 1) == ("drive", 1)
    assert g.to_pin(part("pot"), 0.5) == ("analog", 1.65)
    dark, bright = g.to_pin(part("ldr"), 1)[1], g.to_pin(part("ldr"), 1000)[1]
    assert dark < bright                                          # LDR to vref: more light, more volts
    assert g.to_pin(part("ldr"), 10)[1] == 1.65                   # r10 == r_fixed at 10 lux
    assert g.to_pin(part("ldr", ldr_to="gnd"), 1000)[1] < g.to_pin(part("ldr", ldr_to="gnd"), 1)[1]


def test_output_parts_take_no_user_input():
    with pytest.raises(ValueError, match="output"):
        g.to_pin(part("relay"), 1)


@pytest.mark.parametrize("p, error", [
    ({"name": "x", "type": "lamp", "pin": "GPIO4"}, "not one of"),
    ({"name": "x", "type": "led"}, "no pin"),
    (part("led", active="maybe"), "low or high"),
    (part("servo", min_us=2000, max_us=1000), "min_us"),
    (part("ldr", ldr_to="vcc"), "ldr_to"),
])
def test_bad_parts(p, error):
    assert error in g.check(p)


def test_good_parts():
    assert all(g.check(part(t)) is None for t in g.TYPES)
