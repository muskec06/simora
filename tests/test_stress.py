# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What `simora stress` calls crash, hang, lost and silent, against apps made of a few lines of Python."""
import threading
from types import SimpleNamespace

import pytest

from simora.flashwear import FlashWear
from simora.model import load
from simora.stress import Stress, firsts, forgotten, shape, text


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

    def supply(self, volts):
        self.volts = volts
        if volts <= 1.6:
            self.power_cycle()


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


@pytest.mark.parametrize("engine, frees, result", [("renode", True, "ok"), ("renode", False, "lost"), ("qemu", False, "lost"), ("esp-emu", False, None)])
def test_a_held_bus_must_be_freed_by_the_app(engine, frees, result):
    """One trial for each I2C bus; the part never lets go by itself, so an app that only waits has lost it."""
    def app(r, n):
        if frees and r.held:
            r.held = False
        return ["APP up"] if n == 0 else ["bus error"] if r.held else good(r, n)

    class Board(FakeRun):
        def __init__(self):
            self.held, self.engine = False, self
            super().__init__(app)
            self.models["wall"], self.parts["wall"] = load("sht4x"), self.parts["room"]
            self.board = {"engine": engine, "parts": [{"name": n, "bus": "i2c1"} for n in ("room", "wall")]}

        def hold_bus(self, bus, on):
            self.held = on

        def resets(self):
            return 0
    res = Stress(Board(), window=4).all()
    assert [t["result"] for t in res["trials"] if "holds" in t["what"]] == ([result] if result else []), text(res)
    assert not result or any(t["what"] == "room holds i2c1" for t in res["trials"])


def waits_for_the_end(r, n):   # the supply falls: it saves, and then waits for a power cut that does not come
    r.state["over"] = r.state.get("over") or 1.6 < getattr(r, "volts", 3.3) < 2
    return [] if r.state["over"] else good(r, n)


@pytest.mark.parametrize("app, kinds", [(good, ["ok", "ok"]), (waits_for_the_end, ["hang", "ok"])])
def test_the_app_goes_on_after_a_sag_of_the_supply(app, kinds):
    class Board(FakeRun):
        def __init__(self):
            super().__init__(app)
            self.board = {**self.board, "engine": "renode", "platform": "stm32:STM32L476RG"}
            self.engine = self

        def advance(self, s):
            super().advance(max(1, s))

        def hold_bus(self, bus, on):
            pass

        def resets(self):
            return 0
    res = Stress(Board(), window=4).all()
    assert [t["result"] for t in res["trials"] if t["what"].startswith("supply")] == kinds, text(res)
    assert res["result"] == ("fail" if "hang" in kinds else "pass")


@pytest.mark.parametrize("patient", [False, True])
def test_a_stretched_clock_must_not_stop_the_app(patient):
    def app(r, n):
        if r.line == 1:
            r.line = 0 if not patient else 1   # nine clocks
        return [] if patient and r.line else ["bus error"] if r.line else good(r, n)

    class Board(FakeRun):
        def __init__(self):
            self.line = 0
            super().__init__(app)
            self.engine = self
            self.board = {"engine": "qemu", "parts": [{"name": "room", "bus": "i2c", "pins": {"sda": "GPIO6", "scl": "GPIO7"}}]}

        def hold_wires(self, pins, line):
            self.line = line

        def resets(self):
            return 0
    res = Stress(Board(), window=4).all()
    got = {t["what"]: t["result"] for t in res["trials"]}
    assert (got["room holds GPIO6/GPIO7"], got["room stretches GPIO6/GPIO7"]) == (("hang", "hang") if patient else ("ok", "ok")), text(res)


def test_a_shape_has_no_numbers():
    assert shape("TEMP -3.25 C at 0x4F") == "TEMP # C at #"


def test_a_kept_number_that_starts_again():
    starts = [firsts([f"BOOT {n}, room {t} C, id 0x{7:x}"]) for n, t in ((0, 21.5), (1, 21.7), (2, 21.4), (3, 21.6))]
    assert forgotten(starts, firsts(["BOOT 0, room 21.5 C, id 0x7"])).startswith("0 in ")
    assert not forgotten(starts, firsts(["BOOT 3, room 21.5 C, id 0x7"]))   # the old value; the room is a reading, the id never changed
    kept = [firsts([f"LIMIT {n}"]) for n in (10, 25, 25, 25)]
    assert forgotten(kept, firsts(["LIMIT 10"])) and not forgotten(kept, firsts(["LIMIT 25"]))


class FlashRun(FakeRun):
    """`saves(run, second)`: the app erases a sector in that second; the power goes right after it."""
    def __init__(self, app):
        self.flash = FlashWear({"engine": "renode"})
        super().__init__(app)

    def cut_at_erase(self, n, within):
        for _ in range(int(within)):
            before = self.flash.total()
            self.advance(1)
            if self.flash.total() > before:
                self.power_cycle()
                return True
        return False

    def power_cycle(self):
        if self.state.get("open"):
            self.kept = None
        super().power_cycle()


def erase_first(r, n):   # the usual mistake: erase, then write; the write is done a second later
    if n == 0:
        kept = getattr(r, "kept", None) or 0
        r.flash.erased(0x1000, r.vt)
        r.state["open"] = kept + 1
        return [f"BOOT {kept}"]
    if n == 1:
        r.kept = r.state.pop("open")
    return [f"TEMP {20 + n}.5 C"] if r.read() else ["no sensor"]


def saves_all_the_time(r, n):
    r.flash.erased(0x1000, r.vt)
    return good(r, n)


@pytest.mark.parametrize("app, kind, what", [(erase_first, "lost", "power cut at a flash erase, start 1"), (saves_all_the_time, "wear", "flash wear")])
def test_flash(app, kind, what):
    res = Stress(FlashRun(app), window=4).all()
    assert {"kind": kind, "what": what} in [{k: f[k] for k in ("kind", "what")} for f in res["findings"]], text(res)
    assert {f["kind"] for f in res["findings"]} == {kind}


def dies_after_two_cuts(r, n):   # a counter of starts that runs over: well for a second, then nothing
    if n == 0:
        r.boots = getattr(r, "boots", 0) + 1
    return good(r, n) if r.boots < 5 or n < 2 else []


@pytest.mark.parametrize("app, late", [(good, "ok"), (dies_after_two_cuts, "hang")])
def test_the_later_cuts_are_watched_until_the_normal_work_is_back(app, late):
    run = FakeRun(app)
    check = Stress(run, 4.0, settle=8)
    check.learn()
    took = []
    for n in range(3):
        at = run.vt
        if n == 1 and app is dies_after_two_cuts:
            run.boots = 4
        check.cut(n)
        took.append(run.vt - at)
    assert [t["result"] for t in check.trials][:2] == ["ok", late]
    assert took[0] >= 12 and (max(took[1:]) <= 7 if late == "ok" else took[1] >= 12), took


def slow(r, n):
    return good(r, n) if n % 5 == 0 else []


@pytest.mark.parametrize("app, result", [(slow, "pass"), (lambda r, n: [] if r.state.setdefault("dead", False) or (r.gone() and r.state.update(dead=True)) else slow(r, n), "fail")])
def test_a_slow_rhythm_is_no_hang(app, result):
    run = FakeRun(app)
    run.advance(10)                     # its line came twice: 5 s apart
    check = Stress(run, 4.0, settle=7)
    res = check.all()
    assert check.window == 10.5 and res["result"] == result, res


def test_the_window_has_an_end():
    run = FakeRun(lambda r, n: ["TICK"] if n % 40 == 0 else [])
    run.advance(60)
    check = Stress(run, 4.0, settle=7)
    check.learn()
    assert check.window == 20.0
