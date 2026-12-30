# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""checks/one_folder.py: ESP-IDF builds of all examples at one path (phase 38/01). No compiler here."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))
import one_folder  # noqa: E402

INI = """[env]
framework = espidf   ; the default
[env:chip]
board = x
[env:cube]
framework = stm32cube
[arduino]
framework = arduino
[env:sketch]
extends = arduino
[env:chip_sim]
extends = env:chip
"""


@pytest.fixture
def verino(tmp_path):
    v = tmp_path / "verino"
    for name, text in {"src/vr.h": "1", "library.json": "{}", ".gitignore": ".pio/\nsdkconfig.chip\n",
                       "examples/a/platformio.ini": INI, "examples/a/src/app.cpp": "a", "examples/a/src/only_a.h": "",
                       "examples/a/sdkconfig.defaults": "CONFIG_A=y", "examples/a/sdkconfig.chip": "generated",
                       "examples/b/platformio.ini": INI, "examples/b/src/app.cpp": "b"}.items():
        (v / name).parent.mkdir(parents=True, exist_ok=True)
        (v / name).write_text(text)
    subprocess.run(["git", "init", "-q", str(v)], check=True)
    return v


def test_which_environments_are_esp_idf(verino):
    ex = verino / "examples/a"
    assert [e for e in ("chip", "cube", "sketch", "chip_sim", "unknown") if one_folder.is_idf(ex, e)] == ["chip", "chip_sim"]
    assert not one_folder.is_idf(verino, "chip")   # no platformio.ini


def test_the_next_example_finds_nothing_of_the_last(verino, tmp_path):
    home = tmp_path / "home"
    slot = one_folder.place(verino / "examples/a", home, verino)
    assert (slot / "sdkconfig.defaults").read_text() == "CONFIG_A=y"
    assert not (slot / "sdkconfig.chip").exists()   # what an earlier build in the example's own folder wrote
    (slot / "sdkconfig.chip").write_text("CONFIG_A=y")
    assert one_folder.place(verino / "examples/b", home, verino) == slot   # the same path: the same compile commands
    assert sorted(p.relative_to(slot).as_posix() for p in slot.rglob("*") if p.is_file()) == ["platformio.ini", "src/app.cpp"]
    assert (slot / "src/app.cpp").read_text() == "b"
    (verino / "src/vr.h").write_text("2")   # a change in Verino is there at once
    assert (slot / "../../src/vr.h").read_text() == "2"


def test_only_what_the_scenarios_read_goes_back(verino, tmp_path):
    ex, slot = verino / "examples/a", tmp_path / "slot"
    for name in ("firmware.bin", "firmware.elf", "src/app.cpp.o", "esp-idf/libx.a"):
        (slot / ".pio/build/chip" / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / ".pio/build/chip" / name).write_text("new")
    old = ex / ".pio/build/chip/src/gone.cpp.o"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    one_folder.take_back(slot, ex, "chip")
    out = ex / ".pio/build/chip"
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()) == ["firmware.bin", "firmware.elf", "src/app.cpp.o"]


def test_a_failed_build_leaves_no_old_image(verino, tmp_path, monkeypatch):
    image = verino / "examples/a/.pio/build/chip/firmware.bin"
    image.parent.mkdir(parents=True)
    image.write_text("old")
    monkeypatch.setattr(one_folder.subprocess, "run", failing_pio(one_folder.subprocess.run))
    assert one_folder.main(verino / "examples/a", "chip", tmp_path / "home", verino) == 1
    assert not image.exists()


def failing_pio(real):
    return lambda cmd, **k: subprocess.CompletedProcess(cmd, 1) if cmd[0] == "pio" else real(cmd, **k)


def test_an_overfull_cache_begins_again(tmp_path):
    cache = tmp_path / "cache"
    (cache / "AB").mkdir(parents=True)
    (cache / "AB/x").write_bytes(bytes(100))
    one_folder.trim(cache, 100)
    assert (cache / "AB/x").exists()
    one_folder.trim(cache, 99)
    assert not cache.exists()
