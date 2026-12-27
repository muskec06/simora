# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Lines that ran (simora/dwarfline.py, simora/coverage.py), on ELF files with a line table made here."""
import json
import struct

import pytest

from simora import coverage
from simora.dwarfline import rows
from simora.elfsym import conditional, jumps

FUNC, FILE = 2, 4
BASE = 0x1000


def leb(v):
    out = b""
    while True:
        out += bytes([v & 0x7F | (0x80 if v > 0x7F else 0)])
        v >>= 7
        if not v:
            return out


def line_table(steps, version, file):
    """steps: (address, line, begins a statement); standard opcodes only."""
    prog = b"\0\x05\x02" + struct.pack("<I", steps[0][0])
    at, line, stmt = steps[0][0], 1, True
    for a, n, s in steps:
        prog += b"\x02" + leb(a - at) if a != at else b""
        prog += b"\x03" + (bytes([(n - line) & 0x7F]) if -64 <= n - line < 64 else pytest.fail("a small step only")) if n != line else b""
        prog += b"\x06" if s != stmt else b""
        prog += b"\x01"
        at, line, stmt = a, n, s
    prog += b"\x02\x02\0\x01\x01"   # two bytes on, the end of the sequence
    folder, name = file.rsplit("/", 1)
    if version == 5:   # directory 0 is the compiler's, file 1 the source; names in the table itself
        tables = b"\x01\x01\x08" + b"\x02" + b"/work\0" + folder.encode() + b"\0" + b"\x02\x01\x08\x02\x0b" + b"\x02" + (name.encode() + b"\0\x01") * 2
    else:
        tables = folder.encode() + b"\0\0" + name.encode() + b"\0\x01\0\0\0"
    head = b"\x01" + (b"\x01" if version >= 4 else b"") + b"\x01\xfb\x0e\x0d" + bytes([0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1]) + tables
    body = struct.pack("<H", version) + (b"\x04\0" if version == 5 else b"") + struct.pack("<I", len(head)) + head + prog
    return struct.pack("<I", len(body)) + body


def elf(path, code, steps, version=4, file="src/app.cpp", producer="GNU C++17 12.3.1 -Os -g -O0", machine=40):
    info = struct.pack("<HIB", 4, 0, 4) + b"\x01" + producer.encode() + b"\0" + struct.pack("<I", 0)
    strings = b"\0app.cpp\0app\0"
    symbols = bytes(16) + struct.pack("<IIIBBH", 1, 0, 0, FILE, 0, 0xFFF1) + struct.pack("<IIIBBH", 9, BASE | (machine == 40), len(code), 1 << 4 | FUNC, 0, 1)
    parts = [("", b"", 0, 0, 0, 0), (".text", code, 1, 6, BASE, 0), (".symtab", symbols, 2, 0, 0, 3), (".strtab", strings, 3, 0, 0, 0),
             (".debug_line", line_table(steps, version, file), 1, 0, 0, 0), (".debug_info", struct.pack("<I", len(info)) + info, 1, 0, 0, 0),
             (".debug_abbrev", b"\x01\x11\0\x25\x08\x10\x17\0\0\0", 1, 0, 0, 0)]
    names = b"\0" + b"".join(p[0].encode() + b"\0" for p in parts[1:]) + b".shstrtab\0"
    parts.append((".shstrtab", names, 3, 0, 0, 0))
    data, heads, at = b"", b"", 52
    for name, content, kind, flags, addr, link in parts:
        heads += struct.pack("<10I", names.index(name.encode() + b"\0") if name else 0, kind, flags, addr, at + len(data), len(content), link, 0, 1, 16 if kind == 2 else 0)
        data += content
    head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HHIIIIIHHHHHH", 2, machine, 1, 0, 0, at + len(data), 0, 52, 0, 0, 40, len(parts), len(parts) - 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(head + data + heads)


# cmp; it eq; moveq; movs; b; bx lr
CODE = struct.pack("<6H", 0x2800, 0xBF08, 0x2001, 0x2002, 0xE7FE, 0x4770)
STEPS = [(BASE, 3, True), (BASE, 4, True), (BASE + 2, 5, True), (BASE + 6, 7, True), (BASE + 6, 8, True), (BASE + 8, 9, True), (BASE + 10, 10, True)]


class Engine:
    def __init__(self, *ran):
        self.ran = {BASE + a for a in ran}

    def code_run(self):
        return self.ran


def build(tmp_path, **how):
    out = tmp_path / "work/.pio/build/x"
    elf(out / "firmware.elf", CODE, STEPS, **how)
    elf(out / "src/app.o", CODE, STEPS, **how)
    return coverage.Coverage(out / "firmware.bin")


@pytest.mark.parametrize("version", [3, 4, 5])
def test_the_line_table_of_each_version(tmp_path, version):
    elf(tmp_path / "f.elf", CODE, STEPS, version)
    r = rows(tmp_path / "f.elf")
    assert [(a, n, s) for a, _, n, s, _ in r if n] == STEPS and r[-1][:3] == (BASE + 12, "", 0)
    assert {f for _, f, n, _, _ in r if n} == {"/work/src/app.cpp" if version == 5 else "src/app.cpp"}


def test_without_the_optimiser_every_line_is_known(tmp_path):
    r = build(tmp_path).report(Engine(0, 2, 6))
    assert r["lines"] == {"src/app.cpp": {"ran": [3, 4, 5, 7, 8], "never": [9, 10], "unsure": []}} and r["lines_exact"] and r["lines_percent"] == 71.4


def test_with_it_merged_lines_conditional_ones_and_jumps_are_not_known(tmp_path):
    c = build(tmp_path, producer="GNU C++17 12.3.1 -O0 -g -Os")
    r = c.report(Engine(0, 2, 6))
    assert not r["lines_exact"] and r["lines"]["src/app.cpp"] == {"ran": [3, 4, 8], "never": [], "unsure": [5, 7, 9, 10]}
    assert "3 ran, 0 never, 4 not known (about)" in coverage.text(r) and "src/app.cpp:5-7, src/app.cpp:9-10" in coverage.text(r)
    r = coverage.Coverage(c.build / "firmware.bin").report(Engine(0))
    assert r["lines"]["src/app.cpp"]["never"] == [5, 7, 8]   # nor did the place that they were merged into


def test_a_file_outside_the_project_does_not_count(tmp_path):
    assert "lines" not in build(tmp_path, file="/usr/lib/x.h").report(Engine(0))


def test_the_absolute_path_of_the_project_is_left_out(tmp_path):
    assert list(build(tmp_path, file=f"{tmp_path}/work/src/app.cpp").report(Engine(0))["lines"]) == ["src/app.cpp"]


def test_runs_add_up_by_line_and_lcov_has_them(tmp_path):
    c = build(tmp_path)
    reports = [{"coverage": coverage.Coverage(c.build / "firmware.bin").report(Engine(*ran))} for ran in ((0, 2), (0, 6))]
    both = coverage.together(reports)
    assert both["lines"]["src/app.cpp"]["never"] == [9, 10] and coverage.spans_of(both, "ran") == ["src/app.cpp:3-8"]
    (tmp_path / "r.json").write_text(json.dumps(reports[0]))
    assert coverage.main([tmp_path / "r.json"], 0, False, tmp_path / "out.info") == 0
    assert (tmp_path / "out.info").read_text().splitlines() == ["TN:simora", "SF:src/app.cpp", "DA:3,1", "DA:4,1", "DA:5,1", "DA:7,0", "DA:8,0", "DA:9,0", "DA:10,0", "LF:7", "LH:3",
                                                              "end_of_record"]


def test_the_floor_for_lines(tmp_path):
    r = build(tmp_path).report(Engine(0, 2, 6))
    assert coverage.judge({"min_lines_percent": 71}, r) == ""
    assert coverage.judge({"min_lines_percent": 80}, r) == "71.4 % of the lines ran, asked for 80; never: src/app.cpp:9-10"
    assert "build_src_flags = -g" in coverage.judge({"min_lines_percent": 1}, {**{k: v for k, v in r.items() if k != "lines"}})


def test_jumps_and_returns_of_each_chip(tmp_path):
    for machine, always, others in ((40, [b"\xfe\xe7", b"\x70\x47", b"\x10\xbd", b"\x00\xf0\x00\xb8", b"\xbd\xe8\x10\x80"], [b"\x01\x20", b"\x00\xf0\x00\xf8", b"\x00\xd0"]),
                                    (243, [b"\x01\xa0", b"\x82\x80", b"\x6f\x00\x00\x00", b"\x67\x80\x00\x00"], [b"\x01\x00", b"\xef\x00\x00\x00", b"\x02\x90"]),
                                    (94, [b"\x06\x00\x00", b"\x1d\xf0", b"\x0d\xf0", b"\x90\x00\x00"], [b"\x3d\xf0", b"\x16\x00\x00", b"\x25\x00\x00"])):
        for code, want in [(c, True) for c in always] + [(c, False) for c in others]:
            elf(tmp_path / "j.elf", code.ljust(4, b"\0"), STEPS[:1], machine=machine)
            assert (jumps(tmp_path / "j.elf", [BASE]) == {BASE}) == want, (machine, code.hex())


def test_what_an_it_instruction_makes_conditional(tmp_path):
    elf(tmp_path / "c.elf", struct.pack("<5H", 0xBF0C, 0x2001, 0xF04F, 0x0002, 0x4770), STEPS[:1])   # ite eq; moveq; mov.w ne (4 bytes); bx lr
    assert conditional(tmp_path / "c.elf", [(BASE, BASE + 10)]) == {BASE, BASE + 2, BASE + 4}
