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


OBJECT = b"\x7fELF" + bytes(12) + b"\x01\x00" + bytes(82)   # 100 bytes, e_type 1: relocatable


def test_only_compiled_objects_stay_in_the_cache(tmp_path):
    files = {"AA/object": OBJECT, "AB/archive": b"!<arch>\nx", "AC/sections.ld": b"SECTIONS {}", "AD/image": b"\xe9\x03",
             "AE/linked": OBJECT[:16] + b"\x02\x00", "AF/empty": b""}
    for name, data in {**files, "config": b"{}"}.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(data)
    one_folder.trim(tmp_path)
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == ["archive", "config", "object"]


def test_an_overfull_cache_begins_again(tmp_path):
    cache = tmp_path / "cache"
    (cache / "AB").mkdir(parents=True)
    (cache / "AB/x").write_bytes(OBJECT)
    one_folder.trim(cache, 100)
    assert (cache / "AB/x").exists()
    one_folder.trim(cache, 99)
    assert not cache.exists()


def test_builds_of_one_kind(verino):
    ex = verino / "examples/a"
    base = one_folder.kind(ex, "chip")
    assert one_folder.kind(ex, "chip_sim") == base != one_folder.kind(verino / "examples/b", "chip")   # b has no sdkconfig.defaults
    (ex / "platformio.ini").write_text(INI.replace("extends = env:chip", "extends = env:chip\nbuild_flags = -Iboards/x -DVR_X=1"))
    assert one_folder.kind(ex, "chip_sim")[2] == "-DVR_X=1"


def test_the_parts_of_a_full_run_hold_every_name_once(verino, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import parts
    monkeypatch.setattr(parts, "ROOT", verino.parent / "simora")
    for name, env in (("a", "chip"), ("b", "chip"), ("c", "cube")):
        ex = verino / "examples" / name
        (ex / "sim").mkdir(parents=True)
        (ex / "platformio.ini").write_text(INI)
        (ex / "sdkconfig.defaults").write_text("CONFIG_A=y")
        for f in ("scenario", "scenario-fail"):
            (ex / f"sim/{f}.yaml").write_text(f"firmware: ../.pio/build/{env}/firmware.elf\n")
    assert sorted(sum(parts.parts(2, verino), [])) == ["a", "b", "c"]
    assert parts.work(verino / "examples/c") == (1, [])
