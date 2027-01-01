# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Waits that a run met with little to spare: a right firmware that says one more line at its start would miss them."""
import json
from pathlib import Path

from .runtext import _describe

SPARE = 0.2   # a wait met later than after four fifths of its window is narrow


def narrow(steps: list, results: list) -> list:
    """The steps whose wait ended in the last fifth of its `within`. One behind an `absent` step is left out: the two together measure a time on purpose."""
    found = []
    for i, (st, r) in enumerate(zip(steps, results)):
        window, took = r.get("window_s"), r.get("took_s")
        if window and took is not None and took > (1 - SPARE) * window and not (i and steps[i - 1].get("expect", {}).get("absent")):
            found.append({"n": i + 1, "step": _describe(st), "window_s": window, "took_s": took})
    return found


def text(found: list) -> list:
    return [f"step {x['n']} {x['step']}: met after {1000 * x['took_s']:.3g} of {1000 * x['window_s']:.3g} ms; widen it, unless this time is what the step tests" for x in found]


def last_run(scenario: Path) -> list:
    """What the last run of a scenario says, if its steps are still the same."""
    import yaml
    try:
        report = json.loads((scenario.parent / ".simora" / scenario.stem / "report.json").read_text())
        steps = yaml.safe_load(scenario.read_text()).get("steps", [])
    except (OSError, ValueError, AttributeError, yaml.YAMLError):
        return []
    results = report.get("steps", [])
    if report.get("result") != "pass" or [r["step"] for r in results] != [_describe(st) for st in steps]:
        return []
    return text(narrow(steps, results))
