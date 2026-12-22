# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Panel parts on several pins (Simora plan S3-04, small inputs): a joystick, a rotary encoder, a 7-segment digit.

joystick  A two-axis thumb joystick module (KY-023 style): two potentiometers, X and Y, to ADC pins
          (vref x (0.5 + 0.5 x position), position -1..+1, 0 centred) and a push switch SW to GND (read with
          the pin's pull-up: pressed reads low).
encoder   A mechanical rotary encoder module (KY-040 / EC11 style) with pull-ups on A and B (idle high) and a
          push switch SW to GND. One detent is one full quadrature cycle; clockwise A leads: A falls, B
          falls, A rises, B rises (counter-clockwise B leads). On QEMU the session places the transitions
          2 ms apart in virtual time; on Renode it applies one per slice (a detent in about 0.2 s).
sevenseg  One 7-segment digit driven directly, a pin per segment (a..g and dp) through its resistor;
          common cathode (a segment lights when its pin is high) or common anode (when low). The state is
          the lit segments and the character they show ("?" for a pattern that is no digit or letter).
          Multiplexed displays are left out: the session samples levels per slice, not per millisecond.
"""

KINDS = {
    "joystick": {"x": "adc", "y": "adc", "sw": "in"},
    "encoder": {"a": "in", "b": "in", "sw": "in"},
    "sevenseg": {s: "out" for s in ("a", "b", "c", "d", "e", "f", "g", "dp")},
}
DEFAULTS = {"joystick": {"vref": 3.3}, "encoder": {}, "sevenseg": {"common": "cathode"}}
INPUTS = {"joystick": ("x", "y", "press"), "encoder": ("turn", "press"), "sevenseg": ()}

# segments a..g lit -> character (the usual 7-segment font: digits, a few letters, minus)
FONT = {"abcdef": "0", "bc": "1", "abdeg": "2", "abcdg": "3", "bcfg": "4", "acdfg": "5", "acdefg": "6",
        "abc": "7", "abcdefg": "8", "abcdfg": "9", "abcefg": "A", "cdefg": "b", "adef": "C", "bcdeg": "d",
        "adefg": "E", "aefg": "F", "g": "-", "": " ", "bcefg": "H", "def": "L", "abefg": "P", "cdeg": "o"}


def params(kind: str, p: dict | None) -> dict:
    return {**DEFAULTS[kind], **(p or {})}


def check(kind: str, p: dict) -> str | None:
    if kind == "sevenseg" and p["common"] not in ("cathode", "anode"):
        return "common must be cathode or anode"
    if kind == "joystick" and p["vref"] <= 0:
        return "vref must be above 0"
    return None


CW = [(0, 1), (0, 0), (1, 0), (1, 1)]   # (A, B) after each transition of one clockwise detent from (1, 1)
CCW = [(1, 0), (0, 0), (0, 1), (1, 1)]


def encoder_steps(detents: int) -> list:
    """(A, B) levels to apply one per slice for `detents` detents (negative: counter-clockwise)."""
    return (CW if detents > 0 else CCW) * abs(int(detents))


def joystick_volts(p: dict, position: float) -> float:
    return round(p["vref"] * (0.5 + 0.5 * max(-1.0, min(1.0, float(position)))), 4)


def sevenseg_state(p: dict, levels: dict) -> dict:
    on_level = 1 if p["common"] == "cathode" else 0
    lit = "".join(s for s in "abcdefg" if levels.get(s) == on_level)
    return {"segments": lit + ("." if levels.get("dp") == on_level else ""), "char": FONT.get(lit, "?"),
            "dp": levels.get("dp") == on_level}
