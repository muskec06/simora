# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What a live session says about the code that ran (simora/livecoverage.py), and what a kept build keeps for it, without an engine."""
import asyncio
import threading

from simora import coverage
from simora.bench import Bench
from simora.build import BASE, EXACT, BuildPool, copy_objects
from tests.test_coverage_lines import Engine, elf, BASE as AT, CODE, STEPS
from tests.test_livebattery import session


def running(tmp_path, *ran):
    out = tmp_path / "firmware"
    for f in ("firmware.elf", "src/app.o"):
        elf(out / f, CODE, STEPS, file="/slot/src/app.cpp")
    s = session(tmp_path)
    s.run.engine = Engine(*ran)
    s.run.coverage = coverage.Coverage(out / "firmware.elf", {}, "/slot")   # copied out of its build directory
    return s


def go(s, seconds):
    for _ in range(round(seconds * 10)):
        s.run.vt = round(s.run.vt + 0.1, 6)
        s._coverage_changes()


def said(s):
    return [m for m in s.said if m["t"] == "coverage"]


def test_only_what_changed_is_said(tmp_path):
    s = running(tmp_path, 0, 2)
    go(s, 5)
    assert len(said(s)) == 1 and said(s)[0]["lines"] == {"src/app.cpp": {"ran": [3, 4, 5], "never": [7, 8, 9, 10], "unsure": []}}
    s.run.engine.ran.add(AT + 6)
    go(s, 5)
    assert len(said(s)) == 2 and said(s)[1]["lines"]["src/app.cpp"]["ran"] == [3, 4, 5, 7, 8]


def test_an_update_ends_it(tmp_path):
    s = running(tmp_path, 0)
    go(s, 2)
    s._coverage_ends(2)
    s.run.engine.ran.add(AT + 6)   # the new version's code at the same address
    go(s, 5)
    s._coverage_changes(now=True)
    assert said(s)[-1]["ended"] == 2 and said(s)[-1]["lines"]["src/app.cpp"]["ran"] == [3, 4] and len(said(s)) == 2


def test_without_coverage_nothing_is_said(tmp_path):
    s = session(tmp_path)
    go(s, 5)
    assert not said(s)


def test_the_assistant_reads_the_lines(tmp_path):
    b = Bench(tmp_path, BuildPool(tmp_path / "pool"), lambda m: None)
    (tmp_path / "project/src").mkdir(parents=True)
    (tmp_path / "project/src/app.cpp").write_text("\n".join(f"  line {n};" for n in range(1, 11)))
    b.sess, b.thread = running(tmp_path, 0, 2), threading.current_thread()

    async def wait(_):
        b.sess._apply_inputs()   # the session's thread
    b.wait_vt = wait
    go(b.sess, 2)
    b.sess.run.engine.ran.add(AT + 6)
    got = asyncio.run(b.tool_coverage())
    assert got["lines_never_ran"] == ["src/app.cpp:9-10: line 9;"] and got["functions_never_ran"] == [] and "optimiser" not in got["note"]


def test_no_session_no_answer(tmp_path):
    assert asyncio.run(Bench(tmp_path, BuildPool(tmp_path / "pool"), lambda m: None).tool_coverage()) == "error: no session running"


def test_the_objects_go_with_the_firmware(tmp_path):
    (tmp_path / "build/src/sub").mkdir(parents=True)
    (tmp_path / "build/src/sub/a.cpp.o").write_bytes(b"1")
    (tmp_path / "out/src").mkdir(parents=True)
    (tmp_path / "out/src/old.o").write_bytes(b"2")
    copy_objects(tmp_path / "build", tmp_path / "out")
    assert [p.relative_to(tmp_path).as_posix() for p in (tmp_path / "out").rglob("*.o")] == ["out/src/sub/a.cpp.o"]


def test_exact_lines_are_another_firmware(tmp_path):
    (tmp_path / "p/src").mkdir(parents=True)
    (tmp_path / "p/src/app.cpp").write_text("// app")
    pool = BuildPool(tmp_path / "pool")
    normal = pool._kept(tmp_path / "p", "blackpill", BASE, "x")
    (tmp_path / "p/include").mkdir()
    (tmp_path / "p" / EXACT).touch()
    assert pool._kept(tmp_path / "p", "blackpill", BASE, "x") != normal
