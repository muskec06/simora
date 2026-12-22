# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A brushed DC motor behind an H-bridge driver (Simora plan S3-04, motor parts): no electrics, no torque.

The firmware drives the driver's inputs (levels or PWM); the bridge's truth table turns them into an average
drive between -1 (full reverse) and +1 (full forward) and a mode; a first-order model turns the drive into a
speed and an angle the page draws and the checks read. "The tool decides": the arithmetic lives here.

Driver truth tables (each from its datasheet):
  tb6612  Toshiba TB6612FNG, "H-SW Control Function": IN1 H IN2 L = CW, L H = CCW, H H = short brake,
          L L = stop (outputs off); PWM low = short brake; STBY low = standby (outputs off).
  l298n   ST L298, "Bidirectional DC Motor Control" table: Ven H, C H D L = forward, C L D H = reverse,
          C = D = fast motor stop; Ven L = free running motor stop.
  drv8833 TI DRV8833, "H-Bridge Logic": xIN1 0 xIN2 0 = coast, 1 0 = forward, 0 1 = reverse, 1 1 = brake;
          PWM on one input with the other low (fast decay) or high (slow decay) averages to IN1 - IN2.
With PWM the drive is the average: enable duty x (IN1 - IN2), with each input's level or duty as 0..1.
  fan     A fan on one pin (gpioparts "fan"): the drive is the PWM duty (or the level), one direction, coasting
          when off. A 4-pin PC fan takes 25 kHz PWM on its control line (Intel 4-wire fan specification); its
          tachometer is the fan4 part's (live.py places its pulses in QEMU's virtual time).

Motor model: rpm moves toward the target with time constant tau (driven or short brake: the windings are
loaded) or coast_tau (outputs off: only friction stops it). target = (drive - load) x rpm_max, never past
zero against the drive (a load stalls the motor, it does not turn it back). rpm_max, tau_ms and coast_tau_ms
are the motor's: the defaults are placeholders the user should set from their motor's datasheet.
"""
import math

DRIVERS = {   # role -> "out" (a level) or "pwm"; the order is the pins.h and wiring order
    "tb6612": {"in1": "out", "in2": "out", "pwm": "pwm"},
    "l298n": {"in1": "out", "in2": "out", "en": "pwm"},
    "drv8833": {"in1": "pwm", "in2": "pwm"},
}
DEFAULTS = {"driver": "tb6612", "rpm_max": 200.0, "tau_ms": 100.0, "coast_tau_ms": 500.0}
PWM_HZ = 1000   # what the pin solver checks a PWM pin for; the firmware picks its own frequency


def roles(driver: str) -> dict:
    return DRIVERS[driver]


def check(p: dict) -> str | None:
    if p["driver"] not in DRIVERS:
        return f"driver {p['driver']!r} is not one of {sorted(DRIVERS)}"
    if not (p["rpm_max"] > 0 and p["tau_ms"] > 0 and p["coast_tau_ms"] > 0):
        return "rpm_max, tau_ms and coast_tau_ms must be above 0"
    return None


def drive(driver: str, high: dict) -> tuple[float, str]:
    """high: role -> fraction of time the pin is high (a level is 0 or 1, PWM its duty / 100); a missing
    role reads 0. Returns (drive -1..+1, mode: forward, reverse, brake, coast)."""
    if driver == "fan":   # one pin through a MOSFET (or a 4-pin fan's PWM line): speed is the share of time high
        d = max(0.0, min(1.0, high.get("pwm", 0.0)))
        return (d, "forward") if d > 1e-6 else (0.0, "coast")
    a, b = high.get("in1", 0.0), high.get("in2", 0.0)
    en = high.get("pwm", 1.0) if driver == "tb6612" else high.get("en", 0.0) if driver == "l298n" else 1.0
    d = max(-1.0, min(1.0, en * (a - b)))
    if abs(d) > 1e-6:
        return d, "forward" if d > 0 else "reverse"
    if driver == "l298n":
        return 0.0, "brake" if en > 0 else "coast"            # C = D with Ven H: fast motor stop
    if driver == "tb6612":
        return 0.0, "brake" if (a > 0 and b > 0) or (a != b and en == 0) else "coast"
    return 0.0, "brake" if a > 0 and b > 0 else "coast"


class Motor:
    def __init__(self, params: dict):
        self.p = {**DEFAULTS, **params}
        self.rpm = 0.0
        self.angle = 0.0      # degrees, unbounded (the page takes it modulo 360)
        self.drive, self.mode = 0.0, "coast"
        self.load = 0.0       # 0..1 of the stall load at full drive (the user's slider)

    def set_drive(self, high: dict):
        self.drive, self.mode = drive(self.p["driver"], high)

    def step(self, dt: float):
        """Advance dt seconds: exact for a first-order system with a constant target over dt."""
        if dt <= 0:
            return
        p = self.p
        if self.mode in ("forward", "reverse"):
            s = 1 if self.drive > 0 else -1
            target = s * max(0.0, abs(self.drive) - self.load) * p["rpm_max"]
            tau = p["tau_ms"] / 1000
        else:
            target = 0.0
            tau = (p["tau_ms"] if self.mode == "brake" else p["coast_tau_ms"]) / 1000
        k = math.exp(-dt / tau)
        rpm0 = self.rpm
        self.rpm = target + (rpm0 - target) * k
        # angle: the integral of rpm over dt (rpm/60 rev/s x 360 deg/rev)
        self.angle += 6.0 * (target * dt + (rpm0 - target) * tau * (1 - k))
        if abs(self.rpm) < 1e-3 and target == 0:
            self.rpm = 0.0

    def state(self) -> dict:
        return {"rpm": round(self.rpm, 1), "angle": round(self.angle % 360, 1), "mode": self.mode,
                "drive_pct": round(self.drive * 100, 1), "load": self.load}
