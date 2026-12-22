# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Voltmeter on a pin (plan S3-09a): what a probe on the pin reads over one slice of virtual time.

The values come from the engine's own records, never from what the page shows:

  adc      a voltage put on an ADC input (a scenario's `analog:` step, a pot, NTC, LDR, joystick or tank level):
           the engine's `analog_events` (pin, volts, at_s)
  dac      a DAC output: `dac_events` (pin, mV, at_s)
  pwm      a PWM output: a duty/period summary (`pwm_events`, QEMU's LEDC with pwm_summary) or its edges
  digital  any other output: its level changes (`pin_events`), level x VDD

For a piecewise-constant signal v(t) over the window [t0, t1]: mean = integral(v) / (t1 - t0) and
rms = sqrt(integral(v^2) / (t1 - t0)). For a PWM summary (duty d, an ideal rail-to-rail square wave):
mean = d x VDD, rms = sqrt(d) x VDD. Current is not measured: that needs a circuit solver.
"""
import math

KINDS = ("adc", "dac", "pwm", "digital")


def steps_stats(steps: list, start, t0: float, t1: float) -> dict | None:
    """Mean, RMS, min, max and last value of a step signal over [t0, t1]. `steps` are (at_s, value) in time
    order (any time), `start` the value before the first step (None: unknown until the first step)."""
    v, t = start, t0
    for at, val in steps:   # the value at t0
        if at > t0:
            break
        v = val
    s1 = s2 = 0.0
    lo = hi = v
    span = 0.0
    for at, val in steps:
        if at <= t0:
            continue
        if at > t1:
            break
        if v is not None:
            s1 += v * (at - t)
            s2 += v * v * (at - t)
            span += at - t
        t, v = at, val
        lo = v if lo is None else min(lo, v)
        hi = v if hi is None else max(hi, v)
    if v is not None:
        s1 += v * (t1 - t)
        s2 += v * v * (t1 - t)
        span += t1 - t
    if v is None or span <= 0:
        return None
    return {"v": v, "mean_v": s1 / span, "rms_v": math.sqrt(max(0.0, s2 / span)), "min_v": lo, "max_v": hi}


def meter(pin: str, t0: float, t1: float, vdd: float, *, analog=(), dac=(), pwm=(), edges=(), level=None) -> dict | None:
    """One reading. analog: (pin, volts, at), dac: (pin, mV, at), pwm: (pin, duty %, Hz, at),
    edges: (pin, level, at, previous); `level` the pin's level before t0 if known. All lists may hold other
    pins and any times; only `pin` up to t1 counts. None when nothing is known about the pin yet."""
    def r(d: dict) -> dict:   # mV, 0.1 %, 0.1 Hz: a meter is re-sent only when a reading really changes
        nd = {"duty_pct": 1, "hz": 1}
        return {k: (round(x, nd.get(k, 3)) if isinstance(x, float) else x) for k, x in d.items()}
    a = [(at, v) for p, v, at in analog if p == pin and at <= t1]
    if a:
        s = steps_stats(a, None, t0, t1)
        return r({"pin": pin, "kind": "adc", **s}) if s else None
    d = [(at, mv / 1000) for p, mv, at in dac if p == pin and at <= t1]
    if d:
        s = steps_stats(d, None, t0, t1)
        return r({"pin": pin, "kind": "dac", **s}) if s else None
    w = [(at, duty, hz) for p, duty, hz, at in pwm if p == pin and at <= t1]
    mine = [(at, lv, prev) for p, lv, at, prev in edges if p == pin and at <= t1]
    if level is None and mine and mine[0][2] is not None:   # the level before the first edge
        level = mine[0][2]
    e = [(at, lv * vdd) for at, lv, prev in mine]
    last_e = e[-1][0] if e else -1.0
    if w and w[-1][0] >= last_e:   # the latest news about the pin is a PWM summary
        at, duty, hz = w[-1]
        dd = max(0.0, min(1.0, duty / 100))
        return r({"pin": pin, "kind": "pwm", "mean_v": dd * vdd,
                  "rms_v": math.sqrt(dd) * vdd, "min_v": 0.0 if dd < 1 else vdd, "max_v": vdd if dd > 0 else 0.0,
                  "duty_pct": duty, "hz": hz})
    if not e and level is None:
        return None
    s = steps_stats(e, None if level is None else level * vdd, t0, t1)
    if not s:
        return None
    inside = [x for x in e if t0 < x[0] <= t1]
    rises = [at for at, v in inside if v > 0]
    if len(rises) >= 2:   # a PWM: duty over whole periods only (first to last rising edge); a partial period
        r0, r1 = rises[0], rises[-1]   # at a window's edge skewed a 50 Hz servo by +-1.5 % in 50 ms slices
        hi = steps_stats(e, None if level is None else level * vdd, r0, r1)
        dd = hi["mean_v"] / vdd if hi else 0.0
        return r({"pin": pin, "kind": "pwm", "mean_v": dd * vdd, "rms_v": math.sqrt(dd) * vdd,
                  "min_v": 0.0, "max_v": vdd, "hz": (len(rises) - 1) / (r1 - r0), "duty_pct": 100 * dd})
    return r({"pin": pin, "kind": "digital", **s})
