# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What `simora stress` calls crash, hang, lost and silent, against apps made of a few lines of Python."""
import threading
from types import SimpleNamespace

import pytest

from simora.model import load
from simora.stress import Stress, shape, text


class FakeRun:
    """A run whose firmware is `app(run, second) -> lines`; it reads the part each second when it wants to."""
    def __init__(self, app):
        self.app, self.vt, self.uart, self.second, self.boot = app, 0.0, [], 0, 0
        m = load("sht4x")
        self.models = {"room": m}
        self.parts = {"room": SimpleNamespace(trace=[], lock=threading.Lock(), model=m)}
        self.board = {"parts": [{"name": "room", "bus": "i2c0"}]}
        self.state = {}
        self.advance(2)

    def gone(self):
        return getattr(self.models["room"], "fault", "none") == "unplugged"

    def read(self):
        self.parts["room"].trace.append((self.vt, "N 44 (write refused)" if self.gone() else "R 44 > 61 A8 11"))
        return not self.gone()

    def advance(self, s):
        for _ in range(round(s)):
            self.uart += [(self.vt, x) for x in self.app(self, self.second)]
            self.second += 1
            self.vt += 1

    def power_cycle(self):
        self.second, self.state = 0, {}


def good(r, n):
    if n == 0:
        return ["APP up"]
    return [f"TEMP {20 + n}.5 C"] if r.read() else ["no sensor"]


def crashes(r, n):
    if r.state.get("dead"):
        return []
    out = good(r, n)
    r.state["dead"] = "no sensor" in out
    return ["Guru Meditation Error: Core 0 panic'ed"] if r.state["dead"] else out


def restarts(r, n):
    out = good(r, n)
    if "no sensor" in out:
        r.second = -1
        return []
    return out


def hangs(r, n):
    r.state["dead"] = r.state.get("dead") or (n and not r.read())
    return [] if r.state["dead"] else ["APP up"] if n == 0 else ["TEMP 1 C"]


def silent(r, n):
    if n:
        r.read()
    return ["TEMP 21 C"] if n else ["APP up"]


def says_nothing(r, n):   # if (auto m = imu.read()) print it
    return ["APP up"] if n == 0 else ["TEMP 21 C"] if r.read() else []


def gives_up(r, n):
    if n and not r.state.get("off") and not r.read():
        r.state["off"] = True
    return ["APP up"] if n == 0 else ["alive 1"] if r.state.get("off") else ["alive 1", "TEMP 21 C"]


def mute(r, n):   # prints nothing at all: judged by the bus
    if n and not r.state.get("off"):
        r.state["off"] = not r.read()
    return []


@pytest.mark.parametrize("app, result, kind", [(good, "pass", None), (crashes, "fail", "crash"), (restarts, "fail", "crash"), (hangs, "fail", "hang"),
                                               (silent, "warning", "silent"), (says_nothing, "warning", "silent"), (gives_up, "fail", "lost"), (mute, "fail", "lost")])
def test_each_kind_of_app(app, result, kind):
    res = Stress(FakeRun(app), window=4).all()
    unplugged = next(t for t in res["trials"] if t["what"] == "room unplugged")
    assert (res["result"], unplugged["result"]) == (result, kind or "ok"), text(res)
    assert [t["result"] for t in res["trials"] if t["what"].startswith("power")] == ["ok"] * 3
    assert text(res).splitlines()[-1].startswith(result)


def test_a_shape_has_no_numbers():
    assert shape("TEMP -3.25 C at 0x4F") == "TEMP # C at #"
