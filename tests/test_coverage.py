# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which functions never ran (simora/coverage.py), on small ELF files made here."""
import json
import struct

import pytest

from simora import coverage
from simora.check import check

LOCAL, GLOBAL, WEAK, FUNC, FILE = 0, 1, 2, 2, 4


def elf(path, symbols, kind=2, machine=40):
    """symbols: (name, value, size, binding, type)."""
    names, table = b"\0", bytes(16)
    for name, value, size, binding, sort in symbols:
        table += struct.pack("<IIIBBH", len(names), value, size, binding << 4 | sort, 0, 0xFFF1 if sort == FILE else 1)
        names += name.encode() + b"\0"
    at = 52
    sections = [bytes(40), struct.pack("<10I", 0, 2, 0, 0, at, len(table), 2, 0, 4, 16), struct.pack("<10I", 0, 3, 0, 0, at + len(table), len(names), 0, 0, 1, 0)]
    head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HHIIIIIHHHHHH", kind, machine, 1, 0, 0, at + len(table) + len(names), 0, 52, 0, 0, 40, 3, 2)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(head + table + names + b"".join(sections))


@pytest.fixture
def build(tmp_path):
    """An app of two files; `helper` is a static function in both, and in a library."""
    a = [("main.cpp", 0, 0, LOCAL, FILE), ("_ZL6helperv", 1, 8, LOCAL, FUNC), ("main", 1, 8, GLOBAL, FUNC), ("_ZN4Pump4stopEv", 1, 8, WEAK, FUNC),
         ("_ZN2vr5delayEv", 1, 8, WEAK, FUNC), ("_GLOBAL__sub_I_main", 1, 8, LOCAL, FUNC), ("forgotten", 1, 8, GLOBAL, FUNC)]
    b = [("net.cpp", 0, 0, LOCAL, FILE), ("_ZL6helperv", 1, 8, LOCAL, FUNC), ("_Z4sendi", 1, 8, GLOBAL, FUNC), ("_Z4sendf.isra.0", 1, 8, LOCAL, FUNC)]
    elf(tmp_path / "src/main.o", a, kind=1)
    elf(tmp_path / "src/net/net.cpp.o", b, kind=1)
    elf(tmp_path / "firmware.elf", [("lib.c", 0, 0, LOCAL, FILE), ("_ZL6helperv", 0x101, 8, LOCAL, FUNC), a[0], ("_ZL6helperv", 0x201, 8, LOCAL, FUNC), b[0],
                                    ("_ZL6helperv", 0x301, 8, LOCAL, FUNC), ("_Z4sendf.isra.0", 0x311, 8, LOCAL, FUNC), ("main", 0x401, 8, GLOBAL, FUNC),
                                    ("_ZN4Pump4stopEv", 0x411, 8, WEAK, FUNC), ("_ZN2vr5delayEv", 0x421, 8, WEAK, FUNC), ("_Z4sendi", 0x431, 8, GLOBAL, FUNC)])
    return tmp_path


class Engine:
    def __init__(self, *ran):
        self.ran = set(ran)

    def functions_run(self):
        return self.ran


def test_the_app_s_functions_each_with_its_file_and_no_library_s(build):
    c = coverage.Coverage(build / "firmware.bin")
    assert set(c.at) == {0x200, 0x300, 0x310, 0x400, 0x410, 0x430}   # not the library's helper, not vr::delay
    r = c.report(Engine(0x200, 0x400, 0x430, 0x100))
    assert r["ran"] == ["src/main.cpp: helper", "src/main.cpp: main", "src/net/net.cpp: send(int)"]
    assert r["never"] == ["src/main.cpp: Pump::stop", "src/net/net.cpp: helper", "src/net/net.cpp: send(float)"]
    assert r["not_linked"] == ["src/main.cpp: forgotten"] and (r["functions"], r["percent"]) == (6, 50.0)


def test_what_ran_before_a_power_cut_stays(build):
    c = coverage.Coverage(build / "firmware.bin")
    c.engine_ends(Engine(0x200))
    assert len(c.report(Engine(0x400))["ran"]) == 2


def test_the_verdict(build):
    r = coverage.Coverage(build / "firmware.bin").report(Engine(0x200, 0x400, 0x430))
    assert coverage.judge({}, r) == "" == coverage.judge({"min_percent": 50, "ran": ["main", "src/main.cpp: helper"]}, r)
    assert "asked for 60; never: src/main.cpp: Pump::stop" in coverage.judge({"min_percent": 60}, r)
    assert coverage.judge({"ran": ["Pump::stop"]}, r) == "Pump::stop never ran"
    assert "nothing calls it" in coverage.judge({"ran": ["forgotten"]}, r) and "no function gone" in coverage.judge({"ran": ["gone"]}, r)


def test_runs_add_up_and_two_firmwares_do_not(build, tmp_path, capsys):
    c = [{"coverage": coverage.Coverage(build / "firmware.bin").report(Engine(*ran))} for ran in ((0x200, 0x400), (0x400, 0x410))]
    assert coverage.together(c)["percent"] == 50.0
    for i, r in enumerate(c):
        (tmp_path / f"{i}.json").write_text(json.dumps(r))
    files = [tmp_path / "0.json", tmp_path / "1.json"]
    assert coverage.main(files, 50, False) == 0 and coverage.main(files, 51, False) == 1
    c[1]["coverage"]["never"].pop()
    files[1].write_text(json.dumps(c[1]))
    assert coverage.main(files, 0, False) == 2 and "not of one firmware" in capsys.readouterr().out


def test_without_the_build_directory_it_says_what_is_missing(build):
    with pytest.raises(ValueError, match="build directory is needed"):
        coverage.Coverage(build / "firmware.bin", {"of": ["verino"]})


@pytest.mark.parametrize("symbol, name", [
    ("_ZN12_GLOBAL__N_13digEi", "dig"), ("_ZN12_GLOBAL__N_1L3digEi", "dig"), ("_ZL3foov", "foo"), ("app_main", "app_main"), ("_ZN4PumpC2Ev", "Pump::Pump"),
    ("_ZN4PumpD1Ev", "Pump::~Pump"), ("_ZNK4Pump4rateEv", "Pump::rate"), ("_ZN6verino4TaskILj6144EE5startEv.isra.0", "verino::Task::start"),
    ("_ZZ4mainENUlvE_4_FUNEv", "main lambda 1"), ("_ZN12_GLOBAL__N_14dutsMUlvE0_4_FUNEv", "duts lambda 2"), ("_ZN12_GLOBAL__N_15twiceIiEET_S1_", "twice")])
def test_names_as_in_the_source(symbol, name):
    assert coverage.plain(symbol) == name


def test_esp_emulator_is_refused(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("board: {name: x, engine: esp-emu, machine: esp32c6}\nfirmware: f.bin\ncoverage: {}\nsteps:\n  - expect: {uart: x, within: 1s}\n")
    assert any("coverage: not on esp-emulator" in w for w in check(p)[2])


@pytest.mark.parametrize("symbol, parameters", [("_Z4sendi", "(int)"), ("_ZN12_GLOBAL__N_1L5scaleEf", "(float)"), ("_Z4sendv", "()"), ("_Z4sendPKch.isra.0", "(char const*, uint8_t)"),
                                                ("_Z4send3Foo", " (_Z4send3Foo)")])
def test_overloads_with_their_parameters(symbol, parameters):
    assert coverage.overload(symbol) == parameters
