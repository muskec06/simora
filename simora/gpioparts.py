# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Simple parts on one GPIO pin (Simora plan S3-04b step 3): no bus, no registers.

Outputs (the firmware drives them): led, relay, buzzer, servo, fan, fan4 (with a tachometer), motor and stepper (several pins:
simora/motors.py, simora/steppers.py), shift595 (a 74HC595, simora/shiftreg.py); tank and room, scenes on pins
(simora/scenes.py). Inputs (the user drives them): button,
pir, pot, ldr, ntc. Each turns pin activity into a state the page draws, or a user action into a pin level or
an ADC voltage. The arithmetic lives here, not in the browser ("the tool decides").

Facts:
  servo: TowerPro SG90 datasheet: 50 Hz (20 ms) PWM, ~1 ms pulse = -90 deg, 1.5 ms = 0, ~2 ms = +90 deg.
  ntc:   a thermistor in a divider, the beta equation R(T) = r25 * exp(beta * (1/T - 1/298.15)) (T in kelvin);
         r25 and beta come from the thermistor's datasheet (10 k, 3950 is the common one; set yours).
  ldr:   a photoresistor in a divider: R(lux) = r10 * (lux / 10) ** -gamma, with r10 (resistance at 10 lux)
         and gamma from the part's datasheet; the defaults are placeholders the user should set.
Everything else (active level, which rail a divider goes to) is the user's wiring, a parameter.
"""

TYPES = {
    "led":    {"dir": "out", "params": {"active": "high"}},
    "relay":  {"dir": "out", "params": {"active": "high"}},     # many relay boards are active low: user sets it
    "buzzer": {"dir": "out", "params": {"active": "high"}},
    "servo":  {"dir": "out", "params": {"min_us": 1000, "max_us": 2000}},
    "fan":    {"dir": "out", "params": {"rpm_max": 3000.0, "tau_ms": 1000.0, "coast_tau_ms": 3000.0}},   # motors.py
    "fan4":   {"dir": "out", "params": {"rpm_max": 3000.0, "tau_ms": 1000.0, "coast_tau_ms": 3000.0}},   # + TACH pin
    "motor":  {"dir": "out", "input": "load", "params": {"driver": "tb6612", "rpm_max": 200.0, "tau_ms": 100.0,
                                                          "coast_tau_ms": 500.0}},   # a DC motor and its H-bridge
    "stepper": {"dir": "out", "params": {"driver": "a4988"}},
    "tank":   {"dir": "out", "input": "drain", "params": {}},   # a scene: pump pin out, level pin in (scenes.py)
    "room":   {"dir": "out", "input": "ambient", "params": {}},  # a scene: heater and fan pins, a sensor part
    "joystick": {"dir": "in", "input": "x", "params": {}},       # several pins: simora/panel.py
    "encoder":  {"dir": "in", "input": "turn", "params": {}},
    "sevenseg": {"dir": "out", "params": {}},
    "shift595": {"dir": "out", "params": {"drives": "leds", "common": "cathode"}},   # simora/shiftreg.py
    "tm1637": {"dir": "out", "params": {"digits": 4}},   # simora/tm1637.py
    "shift165": {"dir": "in", "input": "byte", "params": {}},   # simora/shiftreg.py ShiftIn
    "keypad": {"dir": "in", "input": "key", "params": {"layout": "4x4"}},   # simora/keypad.py
    "sevenseg4": {"dir": "out", "params": {"common": "cathode"}},   # simora/muxdisplay.py
    "amux16": {"dir": "in", "input": "c0", "params": {}},   # simora/amux.py: CD74HC4067
    "amux8": {"dir": "in", "input": "c0", "params": {}},    # 74HC4051
    "button": {"dir": "in", "input": "pressed", "params": {"active": "low"}},   # to GND, pull-up in firmware
    "pir":    {"dir": "in", "input": "motion", "params": {"active": "high"}},
    "pot":    {"dir": "analog", "input": "position", "params": {"vref": 3.3}},
    "ntc":    {"dir": "analog", "input": "temperature_c",
               "params": {"vref": 3.3, "r_fixed": 10_000, "r25": 10_000, "beta": 3950, "ntc_to": "vref"}},
    "ldr":    {"dir": "analog", "input": "lux",
               "params": {"vref": 3.3, "r_fixed": 10_000, "r10": 10_000, "gamma": 0.7, "ldr_to": "vref"}},
}


IDLE = {"button": 0, "pir": 0, "pot": 0.5, "ldr": 100, "ntc": 25}   # at session start: released, still, mid, room


MULTI = ("motor", "stepper", "tank", "room", "joystick", "encoder", "sevenseg", "fan4", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8")   # a pin per role
NO_DRIVER = ("tank", "room", "joystick", "encoder", "sevenseg", "fan4", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8")   # its own board


def roles(part: dict) -> tuple[str, dict]:
    """A multi-pin part -> (driver or its own type, {role: out | pwm | adc | in})."""
    from . import motors, muxdisplay, panel, scenes, shiftreg, steppers, tm1637
    t = part["type"]
    if t == "fan4":   # a 4-pin PC fan: PWM in, tachometer out (open collector: the pin's pull-up)
        return t, {"pwm": "pwm", "tach": "in"}
    if t == "keypad":
        from . import keypad
        return t, keypad.roles(part.get("params"))
    if t in ("amux16", "amux8"):
        from . import amux
        return t, dict(amux.KINDS[t])
    if t in NO_DRIVER:
        return t, (scenes.KINDS.get(t) or shiftreg.KINDS.get(t) or tm1637.KINDS.get(t) or muxdisplay.KINDS.get(t)
                   or panel.KINDS[t])
    driver = params(part).get("driver")
    return driver, (motors.roles(driver) if t == "motor" else dict.fromkeys(steppers.DRIVERS[driver], "out"))


def params(part: dict) -> dict:
    return {**TYPES[part["type"]]["params"], **(part.get("params") or {})}


def check(part: dict) -> str | None:
    t = part.get("type")
    if t not in TYPES:
        return f"gpio part {part.get('name')!r}: type {t!r} is not one of {sorted(TYPES)}"
    if not part.get("pin") and not part.get("via"):   # via: on an expander's pin (simora/expanders.py)
        return f"gpio part {part.get('name')!r}: no pin"
    p = params(part)
    if "active" in p and p["active"] not in ("low", "high"):
        return f"gpio part {part['name']!r}: active must be low or high"
    if t == "motor":
        from .motors import check as motor_check, roles
        why = motor_check(p)
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(roles(p["driver"])):   # resolve_parts fills them from the solver
            return f"gpio part {part['name']!r}: a {p['driver']} needs pins {sorted(roles(p['driver']))}"
    if t == "stepper":
        from . import steppers
        sp = steppers.params(p)
        why = steppers.check(sp)
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(steppers.DRIVERS[sp["driver"]]):
            return f"gpio part {part['name']!r}: a {sp['driver']} needs pins {sorted(steppers.DRIVERS[sp['driver']])}"
    if t in ("joystick", "encoder", "sevenseg"):
        from . import panel
        why = panel.check(t, panel.params(t, p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(panel.KINDS[t]):
            return f"gpio part {part['name']!r}: a {t} needs pins {sorted(panel.KINDS[t])}"
    if t == "shift595":
        from . import shiftreg
        why = shiftreg.check(shiftreg.params(p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(shiftreg.KINDS[t]):
            return f"gpio part {part['name']!r}: a 74HC595 needs pins {sorted(shiftreg.KINDS[t])}"
    if t == "sevenseg4":
        from . import muxdisplay
        why = muxdisplay.check(muxdisplay.params(p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
    if t == "keypad":
        from . import keypad
        why = keypad.check(keypad.params(p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(keypad.roles(p)):
            return f"gpio part {part['name']!r}: a {keypad.params(p)['layout']} keypad needs pins {sorted(keypad.roles(p))}"
    if t in ("amux16", "amux8"):
        from . import amux
        pins = part.get("pins")
        if pins is not None and set(pins) != set(amux.KINDS[t]):
            return f"gpio part {part['name']!r}: a {amux.NAMES[t]} needs pins {sorted(amux.KINDS[t])}"
    if t == "shift165":
        from . import shiftreg
        pins = part.get("pins")
        if pins is not None and set(pins) != set(shiftreg.KINDS[t]):
            return f"gpio part {part['name']!r}: a 74HC165 needs pins {sorted(shiftreg.KINDS[t])}"
    if t == "tm1637":
        from . import tm1637
        why = tm1637.check(tm1637.params(p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(tm1637.KINDS[t]):
            return f"gpio part {part['name']!r}: a TM1637 needs pins {sorted(tm1637.KINDS[t])}"
    if t in ("tank", "room"):
        from . import scenes
        why = scenes.check(t, scenes.params(t, p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(scenes.KINDS[t]):
            return f"gpio part {part['name']!r}: a {t} needs pins {sorted(scenes.KINDS[t])}"
    if t in ("fan", "fan4") and not (p["rpm_max"] > 0 and p["tau_ms"] > 0 and p["coast_tau_ms"] > 0):
        return f"gpio part {part['name']!r}: rpm_max, tau_ms and coast_tau_ms must be above 0"
    if t == "servo" and not 0 < p["min_us"] < p["max_us"]:
        return f"gpio part {part['name']!r}: need 0 < min_us < max_us"
    if t == "ntc" and (p["ntc_to"] not in ("vref", "gnd") or p["r25"] <= 0 or p["beta"] <= 0):
        return f"gpio part {part['name']!r}: ntc_to must be vref or gnd, r25 and beta above 0"
    if t == "ldr" and p["ldr_to"] not in ("vref", "gnd"):
        return f"gpio part {part['name']!r}: ldr_to must be vref or gnd"
    return None


def _on(level: int, p: dict) -> bool:
    return bool(level) == (p["active"] == "high")


def from_pin(part: dict, level: int) -> dict:
    """A plain level on an output part's pin -> its state."""
    p = params(part)
    if part["type"] == "servo":
        return {}
    return {"on": _on(level, p)}


def from_pwm(part: dict, duty_pct: float, hz: float) -> dict:
    """PWM on an output part's pin -> its state."""
    p = params(part)
    t = part["type"]
    if t == "servo":
        pulse_us = duty_pct / 100 / hz * 1e6 if hz else 0
        span = p["max_us"] - p["min_us"]
        angle = (pulse_us - p["min_us"]) / span * 180 - 90
        return {"pulse_us": round(pulse_us, 1), "angle": round(max(-90.0, min(90.0, angle)), 1), "hz": hz}
    if t == "buzzer":
        return {"on": 0 < duty_pct < 100, "hz": hz}   # a tone; a steady level is from_pin's case
    lit = duty_pct if p["active"] == "high" else 100 - duty_pct
    return {"on": lit > 0, "brightness_pct": round(lit, 1)}


def to_pin(part: dict, value: float) -> tuple[str, float]:
    """A user action on an input part -> ("drive", level) or ("analog", volts)."""
    p = params(part)
    t = part["type"]
    if t in ("button", "pir"):
        active = bool(value)
        return "drive", int(active == (p["active"] == "high"))
    if t == "pot":
        return "analog", round(max(0.0, min(1.0, float(value))) * p["vref"], 4)
    if t == "ntc":   # the divider's middle: the NTC to vref (or to GND) and r_fixed to the other rail
        import math
        r = p["r25"] * math.exp(p["beta"] * (1 / (float(value) + 273.15) - 1 / 298.15))
        share = p["r_fixed"] / (r + p["r_fixed"]) if p["ntc_to"] == "vref" else r / (r + p["r_fixed"])
        return "analog", round(p["vref"] * share, 4)
    if t == "ldr":
        lux = max(float(value), 0.01)
        r = p["r10"] * (lux / 10) ** -p["gamma"]
        share = p["r_fixed"] / (r + p["r_fixed"]) if p["ldr_to"] == "vref" else r / (r + p["r_fixed"])
        return "analog", round(p["vref"] * share, 4)
    raise ValueError(f"gpio part {part['name']!r} ({t}) is an output; the firmware drives it")
