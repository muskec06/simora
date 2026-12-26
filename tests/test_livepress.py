# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A press and its release that arrive together, in a session that is far behind, still last PRESS_S."""
import queue
from types import SimpleNamespace

from simora.liveinput import PRESS_S, LiveInputs


class Session(LiveInputs):
    def __init__(self):
        self.inputs, self.gpio, self.driven, self.errors = queue.Queue(), {"b": {"type": "button", "name": "b", "pin": "PA0"}}, [], []
        self.run = SimpleNamespace(vt=7.3, parts={}, models={}, engine=None)

    def world(self, key, how, pin, v):
        self.driven.append((self.run.vt, v))

    def emit(self, m):
        self.errors += [m] if m["t"] == "error" else []


def press(s, *values):
    for v in values:
        s.inputs.put(("part", "b", v))
    s._apply_inputs()


def test_a_release_in_the_same_slice_waits():
    s = Session()
    press(s, 1, 0, 1)
    assert not s.errors and len(s.driven) == 1 and s.inputs.qsize() == 2
    s.run.vt += PRESS_S / 2
    press(s)
    assert len(s.driven) == 1
    s.run.vt = 7.3 + PRESS_S + 1e-9
    press(s)
    levels = [v for _, v in s.driven]
    assert len(levels) == 3 and levels[0] == levels[2] != levels[1] and s.inputs.empty()


def test_a_release_later_goes_at_once():
    s = Session()
    press(s, 1)
    s.run.vt += 0.3
    press(s, 0)
    assert not s.errors and len(s.driven) == 2 and s.inputs.empty()
