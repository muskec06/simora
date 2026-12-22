# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A multiplexed 4-digit 7-segment display driven straight from the pins (plan S3-09h): segments a..g and dp are
shared, and each digit's common pin d1..d4 turns that digit on. The firmware lights one digit at a time and goes
round fast enough for the eye to see all four. Decoded from the pin changes in the engine's order, like the
74HC595: while a digit is on, the segment pattern that stays longest is what that digit shows (a pattern that
lives only between two writes, while segments and digit change, is a ghost and loses).

`common`: cathode (a segment lights when its pin is high) or anode (low). `digit_on`: the level of d1..d4 that
turns a digit on: low for a common-cathode digit driven straight from the pin, high through an NPN transistor (and
the reverse for common anode); the default follows `common` for straight drive. Each digit's refresh rate is
measured and reported; whether a person sees flicker at it is not judged here.
"""
from .panel import FONT

SEGMENTS = ("a", "b", "c", "d", "e", "f", "g", "dp")
DIGITS = ("d1", "d2", "d3", "d4")
KINDS = {"sevenseg4": {**{s: "out" for s in SEGMENTS}, **{d: "out" for d in DIGITS}}}
DEFAULTS = {"common": "cathode"}


def params(p: dict | None) -> dict:
    q = {**DEFAULTS, **(p or {})}
    q.setdefault("digit_on", "low" if q["common"] == "cathode" else "high")
    return q


def check(p: dict) -> str | None:
    if p["common"] not in ("cathode", "anode"):
        return "common must be cathode or anode"
    if p["digit_on"] not in ("low", "high"):
        return "digit_on must be low or high"
    return None


class MuxDisplay:
    def __init__(self, p: dict | None = None):
        self.p = params(p)
        self.level = {k: None for k in SEGMENTS + DIGITS}
        self.seg_on = 1 if self.p["common"] == "cathode" else 0
        self.dig_on = 0 if self.p["digit_on"] == "low" else 1
        self.shown = [""] * 4              # the segments each digit showed in its last on-time, "abc." form
        self.since = None                  # when the current pattern of the current digit began
        self.time = {}                     # pattern -> seconds within the current on-time
        self.cur = None                    # the digit that is on (index), None when none or more than one
        self.starts = [[] for _ in DIGITS]   # recent on-times per digit, for the refresh rate

    def _pattern(self) -> str:
        lit = "".join(s for s in SEGMENTS[:7] if self.level[s] == self.seg_on)
        return lit + ("." if self.level["dp"] == self.seg_on else "")

    def _on(self):
        on = [i for i, d in enumerate(DIGITS) if self.level[d] == self.dig_on]
        return on[0] if len(on) == 1 else None

    def edge(self, at: float, role: str, level: int):
        level = 1 if level else 0
        if self.level[role] == level:
            return
        if self.cur is not None and self.since is not None:   # the pattern so far counts for the digit that is on
            pat = self._pattern()
            self.time[pat] = self.time.get(pat, 0.0) + at - self.since
        before = self.cur
        self.level[role] = level
        self.cur = self._on()
        if self.cur != before:
            if before is not None and self.time:
                self.shown[before] = max(self.time.items(), key=lambda kv: kv[1])[0]
            self.time = {}
            if self.cur is not None:
                s = self.starts[self.cur]
                s.append(at)
                del s[:-8]
        self.since = at

    def refresh_hz(self, i: int) -> float | None:
        s = self.starts[i]
        if len(s) < 3:
            return None
        return round((len(s) - 1) / (s[-1] - s[0]), 1) if s[-1] > s[0] else None

    def state(self) -> dict:
        digits = []
        for pat in self.shown:
            lit = pat.rstrip(".")
            digits.append({"segments": pat, "char": FONT.get(lit, "?"), "dp": pat.endswith(".")})
        rates = [self.refresh_hz(i) for i in range(4)]
        return {"text": "".join(d["char"] + ("." if d["dp"] else "") for d in digits), "digits": digits,
                "refresh_hz": min((r for r in rates if r), default=None)}
