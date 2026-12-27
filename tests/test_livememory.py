# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What a live session says about stacks and heap (simora/livememory.py), and `simora stress` about stacks, without an engine."""
import asyncio

from simora.bench import Bench
from simora.stacks import narrow
from tests.test_livebattery import session
from tests.test_stress import FakeRun, good
from simora.stress import Stress


def go(s, seconds, left, heap=None):
    r = s.run
    r.stacks = lambda: [{"stack": "worker", "left": left(r.vt), "size": 2048}] if left else None
    if heap:
        r.heap.report = lambda: heap(r.vt)
    for _ in range(round(seconds * 10)):
        r.vt = round(r.vt + 0.1, 6)
        s._memory_changes()


def notes(s):
    return [m["text"] for m in s.said if m["t"] == "note"]


def test_each_word_once(tmp_path):
    s = session(tmp_path)
    go(s, 3, lambda vt: 900)
    assert not notes(s) and len([m for m in s.said if m["t"] == "memory"]) == 1   # only what changed
    go(s, 9, lambda vt: 100 if vt < 8 else 0)
    assert len(notes(s)) == 2 and "100 bytes were left of 2048" in notes(s)[0] and "ran over its 2048 bytes" in notes(s)[1]


def test_no_memory_no_message(tmp_path):
    s = session(tmp_path)
    go(s, 5, None)
    assert s.said == []


def test_a_loss_must_show_twice(tmp_path):
    def lost(from_s, to_s):
        return lambda vt: {"in_use": 900, "most": 900, "over_s": vt, "lost_per_hour": 5000 if from_s < vt < to_s else 0}
    s = session(tmp_path)
    go(s, 130, lambda vt: 900, lost(20, 40))
    assert not notes(s)                                     # it was gone at 60 s
    s = session(tmp_path)
    go(s, 130, lambda vt: 900, lost(20, 999))
    assert len(notes(s)) == 1 and "5000 bytes an hour" in notes(s)[0]


def test_the_assistant_reads_it(tmp_path):
    bench = Bench(tmp_path / "bench", None, lambda m: None)
    assert asyncio.run(bench.tool_memory()).startswith("error")
    bench.sess = s = session(tmp_path)
    go(s, 3, lambda vt: 100)
    r = asyncio.run(bench.tool_memory())
    assert r["stacks"][0]["left"] == 100 and "nearly full" in r["warnings"][0]


def test_the_border():
    assert not narrow([{"stack": "a", "left": 256}]) and narrow([{"stack": "a", "left": 255}]) and not narrow(None)


def stressed(left):
    run = FakeRun(good)
    run.stacks = lambda: [{"stack": "app", "left": left if run.gone() or run.state.get("deep") else 900}]
    advance = run.advance

    def go_on(s):
        advance(s)
        if run.gone():
            run.state["deep"] = True   # the error path went deeper; until the next power-up
    run.advance = go_on
    return Stress(run, 4.0, settle=4).all()


def test_an_error_path_that_goes_too_deep():
    assert stressed(900)["result"] == "pass"
    near, over = stressed(90), stressed(0)
    assert near["result"] == "warning" and [f["kind"] for f in near["findings"]] == ["stack"]
    assert over["result"] == "fail" and [f["kind"] for f in over["findings"]] == ["overflow"] and over["findings"][0]["what"] == "room unplugged"
