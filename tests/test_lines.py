# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Lines of a model on their way to the board's pins: between slices (runner) and with a bus answer (bridge)."""
import threading
from types import SimpleNamespace

from simora.bridge import lines_suffix
from simora.model import load
from simora.runner import Run


def test_two_lines_of_one_part_both_reach_their_pins():
    m, driven = load("sx1262"), []
    r = SimpleNamespace(models={"radio": m}, parts={"radio": SimpleNamespace(lock=threading.Lock())}, vt=1.0, pin_parts=[],
                        wired=[("radio", "busy", "PB0"), ("radio", "dio1", "PB1")], engine=SimpleNamespace(drive=lambda pin, v: driven.append((pin, v))))
    Run._drive_lines(r)
    driven.clear()
    m.set_line("busy", 1)
    m.set_line("dio1", 1)
    Run._drive_lines(r)
    assert driven == [("PB0", 1), ("PB1", 1)]


def test_a_planned_change_goes_out_with_the_bus_answer_once():
    m = load("ads1220")
    server = SimpleNamespace(model=m, line_pins={"drdy": "gpioPortB:1"})
    m.set_line("drdy", 1)
    m.plan_line("drdy", 0, 0.05)
    assert m.next_change("drdy") == 0.05
    assert lines_suffix([server]) == " L gpioPortB:1 1 gpioPortB:1 0+50000000"
    assert m.next_change("drdy") is None and lines_suffix([server]) == ""
    m.set_line("drdy", 1)                       # something else happened: the level is told again, the plan is off
    assert lines_suffix([server]) == " L gpioPortB:1 1"
