# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Stepper motors (Simora plan S3-04, motor parts step 2): position from the driver's inputs, no torque.

Drivers (each from its datasheet):
  a4988    Allegro A4988: each rising edge on STEP moves one (micro)step, DIR picks the direction (DIR high is
           taken as forward; the real sense depends on how the coils are wired). MS1..MS3 and ENABLE are tied
           on the board: full steps, always enabled. steps_per_rev is the motor's: 200 for a 1.8 deg motor.
  uln2003  ULN2003A darlington array driving a 28BYJ-48 (unipolar, four coils on IN1..IN4). The coil pattern
           is a position in the half-step sequence A, AB, B, BC, C, CD, D, DA (wave drive uses the single
           coils, full step the pairs); moving to the next pattern is one half step, two apart is a full step,
           four apart cannot tell the direction (lost). steps_per_rev 4096 half steps per output turn
           (28BYJ-48: 5.625 deg / 64 stride angle at the motor, 1/64 gearbox).
A step closer to the one before than 1 / max_pps (n / max_pps for a jump of n half steps) is lost: the rotor cannot follow (pull-in rate; the default
is a placeholder the user sets from their motor). Input changes closer than SETTLE_S are one change: a
firmware writing four pins one after another passes through patterns the rotor never sees.
"""

DRIVERS = {"a4988": ("step", "dir"), "uln2003": ("in1", "in2", "in3", "in4")}
DEFAULTS = {"a4988": {"steps_per_rev": 200, "max_pps": 1000.0},
            "uln2003": {"steps_per_rev": 4096, "max_pps": 1000.0}}   # 28BYJ-48 in half steps
SETTLE_S = 50e-6
HALF = [frozenset(s) for s in ("a", "ab", "b", "bc", "c", "cd", "d", "da")]   # coils a..d = IN1..IN4
COIL = {"in1": "a", "in2": "b", "in3": "c", "in4": "d"}


def params(p: dict) -> dict:
    driver = (p or {}).get("driver", "a4988")
    return {"driver": driver, **DEFAULTS.get(driver, {}), **(p or {})}


def check(p: dict) -> str | None:
    if p["driver"] not in DRIVERS:
        return f"driver {p['driver']!r} is not one of {sorted(DRIVERS)}"
    if not (p["steps_per_rev"] > 0 and p["max_pps"] > 0):
        return "steps_per_rev and max_pps must be above 0"
    return None


class Stepper:
    def __init__(self, p: dict):
        self.p = params(p)
        self.level = {r: 0 for r in DRIVERS[self.p["driver"]]}
        self.pos = 0            # steps (half steps for the 28BYJ-48)
        self.lost = 0           # steps the rotor could not follow, or patterns with no direction
        self.last_step = None   # virtual time of the last step taken
        self.phase = None       # uln2003: index in HALF of the coils now on
        self.pending = None     # uln2003: time of an input change not yet settled
        self.recent = []        # (time, pos) for the speed over the last 0.25 s

    def _move(self, at: float, n: int):
        gap = abs(n) / self.p["max_pps"]   # max_pps counts the motor's own steps (half steps for a 28BYJ-48)
        if self.last_step is not None and at - self.last_step < gap * 0.999:
            self.lost += abs(n)
            return False
        self.pos += n
        self.last_step = at
        self.recent.append((at, self.pos))
        return True

    def edge(self, at: float, role: str, level: int):
        """One input level change at virtual time `at` (events in time order)."""
        if self.p["driver"] == "a4988":
            rising = role == "step" and level and not self.level["step"]
            self.level[role] = level
            if rising:
                self._move(at, 1 if self.level["dir"] else -1)
            return
        if self.pending is not None and at - self.pending >= SETTLE_S:
            self._settle(self.pending)
        self.level[role] = level
        self.pending = at

    def _settle(self, at: float):
        self.pending = None
        on = frozenset(COIL[r] for r, v in self.level.items() if v)
        if not on:
            return                  # all coils off: the rotor stays where it is
        if on not in HALF:
            self.lost += 1          # A and C together (or three coils): no position to pull to
            return
        i = HALF.index(on)
        if self.phase is not None:
            d = (i - self.phase) % 8
            if d == 4:
                self.lost += 4
            elif d:
                if not self._move(at, d if d < 4 else d - 8):
                    return          # too fast: the rotor stays at the old pattern
        self.phase = i

    def run_to(self, vt: float):
        if self.pending is not None and vt - self.pending >= SETTLE_S:
            self._settle(self.pending)
        self.recent = [(t, x) for t, x in self.recent if vt - t <= 0.25]

    def state(self, vt: float) -> dict:
        spr = self.p["steps_per_rev"]
        pps = 0.0
        if len(self.recent) >= 2 and vt - self.recent[-1][0] < 0.1:
            (t0, x0), (t1, x1) = self.recent[0], self.recent[-1]
            pps = (x1 - x0) / (t1 - t0) if t1 > t0 else 0.0
        return {"steps": self.pos, "angle": round(self.pos / spr * 360 % 360, 1),
                "turns": round(self.pos / spr, 3), "rpm": round(pps / spr * 60, 1), "lost": self.lost}
