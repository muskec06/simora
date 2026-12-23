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
