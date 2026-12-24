# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Build slots (S3-03): syncing a project into a slot keeps unchanged files untouched."""
import os
import subprocess
import time

import pytest

from simora import build
from simora.build import project_files, sync


def test_sync_writes_only_changes_and_removes_stale(tmp_path):
    proj, slot = tmp_path / "p", tmp_path / "s"
    (proj / "src").mkdir(parents=True)
    (proj / "src" / "app.cpp").write_text("int a;")
    (proj / "platformio.ini").write_text("[env:x]")
    (proj / ".pio").mkdir()
    (proj / ".pio" / "junk").write_text("build output")
    assert sync(proj, slot) == {"written": 2, "removed": 0}
    os.utime(slot / "platformio.ini", (1, 1))
    (slot / ".simora-lock").write_text("")
    (slot / "src" / "old.cpp").write_text("stale")
    (proj / "src" / "app.cpp").write_text("int b;")
    assert sync(proj, slot) == {"written": 1, "removed": 1}
    assert (slot / "platformio.ini").stat().st_mtime == 1   # unchanged content: time kept
    assert (slot / "src" / "app.cpp").read_text() == "int b;"
    assert not (slot / "src" / "old.cpp").exists() and (slot / ".simora-lock").exists()
    assert ".pio/junk" not in project_files(proj)


def test_overlay_takes_only_user_sources_into_the_base(tmp_path):
    from simora.build import overlay
    base, proj = tmp_path / "base", tmp_path / "proj"
    for d, files in ((base, {"platformio.ini": "base", "CMakeLists.txt": "b", "src/CMakeLists.txt": "glob", "src/app.cpp": "demo"}),
                     (proj, {"platformio.ini": "user", "src/app.cpp": "user app", "src/CMakeLists.txt": "user cmake",
                             "include/pins.h": "pins", "lib/x/x.h": "lib"})):
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text)
    got = {r: p.read_text() for r, p in overlay(proj, base).items()}
    assert got == {"platformio.ini": "base", "CMakeLists.txt": "b", "src/CMakeLists.txt": "glob",
                   "src/app.cpp": "user app", "include/pins.h": "pins"}


def test_compiler_errors_are_found_above_the_summary_and_deduplicated():
    from simora.build import compiler_errors
    log = "\n".join(["Compiling .pio/build/x/src/app.cpp.o",
                     "src/app.cpp:50:44: error: 'ETH_CS' is not a member of 'pins'",
                     "   50 |   vr::net::W5500{spi, pins::ETH_CS}",
                     "src/app.cpp:50:44: error: 'ETH_CS' is not a member of 'pins'",
                     "*** [.pio/build/x/src/app.cpp.o] Error 1"] + ["ld: warning: _close is not implemented"] * 20
                    + ["========== 1 failed, 0 succeeded in 00:00:02.0 =========="])
    assert compiler_errors(log) == ["src/app.cpp:50:44: error: 'ETH_CS' is not a member of 'pins'",
                                    "    50 |   vr::net::W5500{spi, pins::ETH_CS}"]


def test_run_logged_reports_steps_and_keeps_both_streams(tmp_path):
    from simora.build import compiler_errors, run_logged
    seen = []
    script = "echo Reading; echo Compiling a.o; echo 'a.c:1:2: error: no' >&2; echo Compiling b.o; echo Linking x.elf; exit 3"
    code, log = run_logged(["sh", "-c", script], tmp_path, 10, lambda step, n: seen.append((step, n)))
    assert code == 3 and log.count("Compiling ") == 2 and compiler_errors(log) == ["a.c:1:2: error: no"]
    assert seen[:2] == [("prepare", 0), ("compile", 1)] and seen[-1] == ("link", 2)


def test_run_logged_ends_a_build_and_its_children_at_the_time_limit(tmp_path):
    from simora.build import run_logged
    t0 = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        run_logged(["sh", "-c", "sleep 30 & sleep 30"], tmp_path, 0.5)
    assert time.monotonic() - t0 < 10


def test_a_driver_the_clone_does_not_have_is_left_out(tmp_path, monkeypatch):
    (tmp_path / "drivers" / "bme280").mkdir(parents=True)
    monkeypatch.setenv("VERINO_DRIVERS_DIR", str(tmp_path))
    line = "  symlink://${{sysenv.VERINO_DRIVERS_DIR}}/drivers/{}\n"
    ini = "[env]\nlib_deps =\n" + line.format("bme280") + line.format("eeprom24") + "lib_ldf_mode = off\n"
    assert build.present_drivers(ini) == ini.replace(line.format("eeprom24"), "")
    monkeypatch.delenv("VERINO_DRIVERS_DIR")
    assert build.present_drivers(ini) == ini


def _base_pool(tmp_path, monkeypatch):
    """A pool on a small base, with a fake compiler that writes firmware.elf from the source and counts its runs."""
    base, lib = tmp_path / "base", tmp_path / "verino"
    for p, text in ((base / "platformio.ini", "[env:x]"), (lib / "src" / "v.h", "1")):
        p.parent.mkdir(parents=True)
        p.write_text(text)
    monkeypatch.setenv("VERINO_DIR", str(lib))
    monkeypatch.setenv("VERINO_DRIVERS_DIR", str(tmp_path / "none"))
    monkeypatch.setenv("PLATFORMIO_CORE_DIR", str(tmp_path / "pio"))
    runs = []

    def fake(cmd, cwd, timeout, progress=None):
        runs.append(cwd.name)
        elf = cwd / ".pio" / "build" / "x" / "firmware.elf"
        elf.parent.mkdir(parents=True, exist_ok=True)
        src = (cwd / "src" / "app.cpp").read_text()
        elf.write_text("elf of " + src)
        return (1 if "bad" in src else 0), "Compiling a\n"
    monkeypatch.setattr(build, "run_logged", fake)

    def go(name, src, pool=build.BuildPool(tmp_path / "root", 2)):
        (tmp_path / name / "src").mkdir(parents=True, exist_ok=True)
        (tmp_path / name / "src" / "app.cpp").write_text(src)
        return pool.build(tmp_path / name, "x", tmp_path / name / "out", base=base)
    return go, runs, lib


def test_the_same_sources_are_compiled_once_for_every_session(tmp_path, monkeypatch):
    go, runs, lib = _base_pool(tmp_path, monkeypatch)
    assert not go("a", "one").get("cached")
    r = go("b", "one")   # another session, the same project
    assert r["cached"] and r["compiled"] == 0 and len(runs) == 1
    assert (tmp_path / "b" / "out" / "firmware.elf").read_text() == "elf of one" and r["firmware"].endswith("b/out/firmware.elf")
    assert not go("b", "two").get("cached")
    for _ in range(2):   # a failed build is not kept
        assert not go("b", "bad")["ok"]
    assert len(runs) == 4
    (lib / "src" / "v.h").write_text("2 changed")   # another library: compiled again
    assert not go("a", "one").get("cached") and len(runs) == 5


def test_a_slot_with_todays_libraries_comes_before_a_stale_one(tmp_path, monkeypatch):
    go, runs, lib = _base_pool(tmp_path, monkeypatch)
    root = tmp_path / "root"
    for k, libs in ((0, "old"), (1, build.library_key(tmp_path / "base"))):
        d = root / f"x-{k}"
        (d / ".pio" / "build" / "x").mkdir(parents=True)
        (d / ".simora-libs").write_text(libs)
        (d / ".simora-used").write_text("")
        os.utime(d / ".simora-used", (k + 1, k + 1))   # the stale slot is the least recently used one
    go("a", "one")
    assert runs == ["x-1"]


def test_kept_firmware_stays_under_its_limit(tmp_path, monkeypatch):
    go, runs, lib = _base_pool(tmp_path, monkeypatch)
    monkeypatch.setattr(build.BuildPool, "KEEP_BYTES", 1000)
    for k in range(12):
        go("a", f"source {k}")
    kept = [d for d in (tmp_path / "root" / "firmware").iterdir() if d.is_dir()]
    assert 1 <= len(kept) < 12 and go("a", "source 11")["cached"]


def test_a_kept_folder_that_another_server_removes_does_not_fail_a_build(tmp_path, monkeypatch):
    go, runs, lib = _base_pool(tmp_path, monkeypatch)
    go("a", "one")
    real = build.Path.iterdir

    def iterdir(self):   # a listed folder is gone by the time it is looked at
        yield from real(self)
        if self.name == "firmware":
            yield self / "gone"
    monkeypatch.setattr(build.Path, "iterdir", iterdir)
    monkeypatch.setattr(build.Path, "is_dir", lambda self, **k: True if self.name == "gone" else build.os.path.isdir(self))
    assert go("a", "two")["ok"] and go("a", "two")["cached"]


def test_sources_that_change_during_the_build_are_not_kept(tmp_path, monkeypatch):
    go, runs, lib = _base_pool(tmp_path, monkeypatch)
    real = build.run_logged

    def slow(cmd, cwd, timeout, progress=None):
        (tmp_path / "a" / "src" / "app.cpp").write_text("two")
        return real(cmd, cwd, timeout, progress)
    monkeypatch.setattr(build, "run_logged", slow)
    go("a", "one")
    monkeypatch.setattr(build, "run_logged", real)
    assert not go("b", "one").get("cached") and not go("b", "two").get("cached")


def test_a_server_clears_the_folders_of_dead_ones_only(tmp_path):
    from simora.app import clear_old
    for n in (f"bench-{os.getpid()}-1", "bench-99999999-1", "bench-3", "evals"):
        (tmp_path / n).mkdir()
    clear_old(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"bench-{os.getpid()}-1", "evals"]


def test_first_builds_run_one_at_a_time_until_one_has_installed_the_tools(tmp_path, monkeypatch):
    """Two first builds on a new machine install the same PlatformIO packages into each other and both fail (seen in Actions)."""
    import threading
    import time
    go, _, _ = _base_pool(tmp_path, monkeypatch)
    inner, now, most = build.run_logged, [0], [0, 1]

    def slow(*a, **k):
        now[0] += 1
        most[0] = max(most[0], now[0])
        until = time.monotonic() + (0.3 if most[1] == 1 else 5.0)   # side by side: wait for the other one, however busy the computer is
        while time.monotonic() < until and most[0] < 2:
            time.sleep(0.01)
        now[0] -= 1
        return inner(*a, **k)
    monkeypatch.setattr(build, "run_logged", slow)

    def two(a, b):
        most[0] = 0
        ts = [threading.Thread(target=go, args=(n, n)) for n in (a, b)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        return most[0]
    assert two("a", "b") == 1
    most[1] = 2
    for k in (0, 1):   # both slots have been built: no build waits for another one's framework
        elf = tmp_path / "root" / f"x-{k}" / ".pio" / "build" / "x" / "firmware.elf"
        elf.parent.mkdir(parents=True, exist_ok=True)
        elf.write_text("")
    assert two("c", "d") == 2   # the tools are there: side by side again


def test_a_build_waits_for_the_first_one_of_its_board(tmp_path, monkeypatch):
    """Two cold builds side by side compile the framework twice; the second one takes the slot of the first instead, and says that it waits."""
    import threading
    go, runs, _ = _base_pool(tmp_path, monkeypatch)
    inner, started, end = build.run_logged, threading.Event(), threading.Event()

    def slow(*a, **k):
        started.set()
        end.wait(10)
        return inner(*a, **k)
    monkeypatch.setattr(build, "run_logged", slow)
    first = threading.Thread(target=go, args=("a", "one"))
    first.start()
    started.wait(10)
    steps = []
    threading.Timer(1.2, end.set).start()
    (tmp_path / "b" / "src").mkdir(parents=True)
    (tmp_path / "b" / "src" / "app.cpp").write_text("two")
    pool = build.BuildPool(tmp_path / "root", 2)
    r = pool.build(tmp_path / "b", "x", tmp_path / "b" / "out", base=tmp_path / "base", progress=lambda step, n, cold: steps.append(step))
    first.join()
    assert r["ok"] and runs == ["x-0", "x-0"] and steps == ["wait"]


def test_a_lost_object_folder_is_built_once_more(tmp_path, monkeypatch):
    go, runs, _ = _base_pool(tmp_path, monkeypatch)
    inner, logs = build.run_logged, ["Fatal error: can't create .pio/build/x/a.o: No such file or directory\n", ""]

    def lost(*a, **k):
        code, log = inner(*a, **k)
        return (1, logs.pop(0)) if logs[0] else (code, log)
    monkeypatch.setattr(build, "run_logged", lost)
    assert go("a", "one")["ok"] and len(runs) == 2
    assert not go("b", "bad")["ok"] and len(runs) == 3   # the user's own error: once


def test_new_defaults_replace_the_generated_sdkconfig(tmp_path):
    base, proj, slot = tmp_path / "base", tmp_path / "p", tmp_path / "slot"
    for p, text in ((base / "sdkconfig.defaults", "A=1"), (base / "platformio.ini", "[env:x]"), (proj / "src" / "app.cpp", "1")):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    build.sync(proj, slot, base)
    (slot / "sdkconfig.x").write_text("made by ESP-IDF")
    build.sync(proj, slot, base)
    assert (slot / "sdkconfig.x").exists()
    (base / "sdkconfig.defaults").write_text("A=2")
    build.sync(proj, slot, base)
    assert not (slot / "sdkconfig.x").exists() and (slot / "sdkconfig.defaults").read_text() == "A=2"
