"""Simple parts on one GPIO pin (Simora plan S3-04b step 3): no bus, no registers.

Outputs (the firmware drives them): led, relay, buzzer, servo, motor and stepper (several pins:
simora/motors.py, simora/steppers.py); tank and room, scenes on pins (simora/scenes.py). Inputs (the user drives them): button,
pir, pot, ldr. Each turns pin activity into a state the page draws, or a user action into a pin level or
an ADC voltage. The arithmetic lives here, not in the browser ("the tool decides").

Facts:
  servo: TowerPro SG90 datasheet: 50 Hz (20 ms) PWM, ~1 ms pulse = -90 deg, 1.5 ms = 0, ~2 ms = +90 deg.
  ldr:   a photoresistor in a divider: R(lux) = r10 * (lux / 10) ** -gamma, with r10 (resistance at 10 lux)
         and gamma from the part's datasheet; the defaults are placeholders the user should set.
Everything else (active level, which rail a divider goes to) is the user's wiring, a parameter.
"""

TYPES = {
    "led":    {"dir": "out", "params": {"active": "high"}},
    "relay":  {"dir": "out", "params": {"active": "high"}},     # many relay boards are active low: user sets it
    "buzzer": {"dir": "out", "params": {"active": "high"}},
    "servo":  {"dir": "out", "params": {"min_us": 1000, "max_us": 2000}},
    "motor":  {"dir": "out", "input": "load", "params": {"driver": "tb6612", "rpm_max": 200.0, "tau_ms": 100.0,
                                                          "coast_tau_ms": 500.0}},   # a DC motor and its H-bridge
    "stepper": {"dir": "out", "params": {"driver": "a4988"}},
    "tank":   {"dir": "out", "input": "drain", "params": {}},   # a scene: pump pin out, level pin in (scenes.py)
    "room":   {"dir": "out", "input": "ambient", "params": {}},  # a scene: heater and fan pins, a sensor part   # simora/steppers.py fills the motor's defaults
    "button": {"dir": "in", "input": "pressed", "params": {"active": "low"}},   # to GND, pull-up in firmware
    "pir":    {"dir": "in", "input": "motion", "params": {"active": "high"}},
    "pot":    {"dir": "analog", "input": "position", "params": {"vref": 3.3}},
    "ldr":    {"dir": "analog", "input": "lux",
               "params": {"vref": 3.3, "r_fixed": 10_000, "r10": 10_000, "gamma": 0.7, "ldr_to": "vref"}},
}


IDLE = {"button": 0, "pir": 0, "pot": 0.5, "ldr": 100}   # user value at session start: released, still, mid, room


def params(part: dict) -> dict:
    return {**TYPES[part["type"]]["params"], **(part.get("params") or {})}


def check(part: dict) -> str | None:
    t = part.get("type")
    if t not in TYPES:
        return f"gpio part {part.get('name')!r}: type {t!r} is not one of {sorted(TYPES)}"
    if not part.get("pin"):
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
    if t in ("tank", "room"):
        from . import scenes
        why = scenes.check(t, scenes.params(t, p))
        if why:
            return f"gpio part {part['name']!r}: {why}"
        pins = part.get("pins")
        if pins is not None and set(pins) != set(scenes.KINDS[t]):
            return f"gpio part {part['name']!r}: a {t} needs pins {sorted(scenes.KINDS[t])}"
    if t == "servo" and not 0 < p["min_us"] < p["max_us"]:
        return f"gpio part {part['name']!r}: need 0 < min_us < max_us"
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
    if t == "ldr":
        lux = max(float(value), 0.01)
        r = p["r10"] * (lux / 10) ** -p["gamma"]
        share = p["r_fixed"] / (r + p["r_fixed"]) if p["ldr_to"] == "vref" else r / (r + p["r_fixed"])
        return "analog", round(p["vref"] * share, 4)
    raise ValueError(f"gpio part {part['name']!r} ({t}) is an output; the firmware drives it")
