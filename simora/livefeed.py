# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Signals in a live session (phase 26/01): a sensor input or an ADC pin follows tones, noise or a recording (a part of live.LiveSession).

The client names a signal as a scenario does (simora/signals.py), with one difference: a recording comes as text, `csv`, because the page and the
engines need not be on one machine; `file` is refused, it would read this machine's files. Checked before it is queued, so the client hears why not."""
import hashlib
import math

from .signals import Signal, label

MAX_CSV = 3_000_000        # characters; a message holds 4 MiB
SCOPE_POINTS = 4000        # of a signal in one capture or meter window, at least
SCOPE_POINTS_MAX = 50_000


def client_signal(spec, folder) -> tuple:
    """(spec as in a scenario, Signal, short text). ValueError with a sentence for one that cannot work."""
    from .check import signal_problem
    if not isinstance(spec, dict):
        raise ValueError("a signal is an object, e.g. {\"sine\": {\"amp\": 1, \"hz\": 50}, \"offset\": 1.5}")
    if "file" in spec:
        raise ValueError("send the recording's text as csv, not a file name")
    spec, name = dict(spec), None
    if "csv" in spec:
        text = spec.pop("csv")
        if not isinstance(text, str) or len(text) > MAX_CSV:
            raise ValueError(f"csv is the recording as text, at most {MAX_CSV:,} characters")
        name = "signal-" + hashlib.sha256(text.encode()).hexdigest()[:16] + ".csv"
        (folder / name).write_text(text)
        spec["file"] = name
    if problem := signal_problem(spec):
        raise ValueError(problem)
    s = Signal(spec, folder)
    return spec, s, f"recording, {len(s.samples)} samples at {s.rate:g} Hz" if name else label(spec)


def scope_steps(signal: Signal, since: float, t0: float, t1: float) -> list:
    """The signal as [(t, value)] steps over a window: 8 points in a period of its fastest tone, a recording's own samples,
    as far as SCOPE_POINTS_MAX goes."""
    fastest = max((w / (2 * math.pi) for _, w, _ in signal.tones), default=0) * 8
    n = int(min(SCOPE_POINTS_MAX, max(SCOPE_POINTS, (t1 - t0) * max(fastest, signal.rate if signal.samples else 0))))
    return [(t, signal.at(t - since)) for t in (t0 + (t1 - t0) * k / n for k in range(n + 1))]


class LiveFeed:
    _follows = {}   # ADC pin -> (Signal, session time it began); a new dict for each session once one is set

    def feed(self, part: str | None, spec: dict, what: str | None = None, pin: str | None = None):
        """A part's input (`what`; a pot, LDR or NTC: the volts at its pin) or an ADC `pin` follows a signal until it is set again."""
        from .check import analog_signal_problems, input_problems
        given = spec
        spec, signal, text = client_signal(spec, self.out)
        g = self.gpio.get(part) if part else None
        if g:
            if g.get("type") not in ("pot", "ldr", "ntc") or g.get("via"):
                raise ValueError(f"{part}: a signal goes to a sensor's input, a pot, LDR or NTC, or an ADC pin")
            pin = g["pin"]
        if pin:
            problems = analog_signal_problems(spec, self.out, self.run.board.get("engine", "renode"))
        else:
            if part not in self.run.models:
                raise ValueError(f"no part {part!r}")
            problems = input_problems(self.run.models[part].spec, {what: spec}, part, self.out)
        if problems:
            raise ValueError("; ".join(problems))
        self.inputs.put(("feed", None if pin and not g else part, what, pin, signal, text, given))

    def _feed(self, part, what, pin, signal, text, given=None):
        r, self._spec = self.run, given
        if pin:
            r.engine.follow(pin, signal, r.vt - getattr(r, "t0", 0.0))
            self._world[pin] = ("follow", (pin, signal, r.vt))
            self._follows = {**self._follows, pin: (signal, r.vt)}
            self.emit({"t": "analog", "vt": round(r.vt, 3), "pin": pin, "volts": round(signal.mean(), 4), "signal": text, **({"part": part} if part else {})})
        else:
            r.parts[part].set_input(what, signal)
            self.emit({"t": "input", "vt": round(r.vt, 3), "part": part, "input": what, "value": round(signal.mean(), 4), "signal": text})

    def _signal_events(self, events: list, t0: float, t1: float) -> list:
        """The engine's records of voltages put on pins, with the signals a pin follows worked out for the window."""
        out = events
        for pin, (signal, since) in self._follows.items():
            if since < t1:
                out = [e for e in out if e[0] != pin or e[2] < since] + [(pin, v, t) for t, v in scope_steps(signal, since, max(t0, since), t1)]
        return out
