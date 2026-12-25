# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Inputs that follow a signal (simora/signals.py) and what the check says about one that cannot work."""
import math
import struct
from pathlib import Path

import pytest

from simora.check import _inputs
from simora.model import load
from simora.signals import Signal


def test_tones_add_up():
    s = Signal({"sine": [{"amp": 2, "hz": 50}, {"amp": 1, "hz": 120, "phase_deg": 90}], "offset": 10})
    for t in (0, 0.0031, 1.7):
        assert s.at(t) == pytest.approx(10 + 2 * math.sin(2 * math.pi * 50 * t) + math.cos(2 * math.pi * 120 * t))
    assert s.span() == (7, 13)


def test_csv_holds_each_sample_and_the_last(tmp_path):
    (tmp_path / "a.csv").write_text("t,v\n0,1\n1,-2\n2,4\n")
    spec = {"file": "a.csv", "rate_hz": 100, "column": 2, "scale": 10}
    s = Signal(spec, tmp_path)
    assert [s.at(t) for t in (0, 0.0099, 0.01, 0.0299, 0.03, 9)] == [10, 10, -20, 40, 40, 40]
    assert [Signal(spec | {"repeat": True}, tmp_path).at(t) for t in (0.03, 0.04)] == [10, -20]
    assert s.span() == (-20, 40)


@pytest.mark.parametrize("name, code", [("a.i16", "<6h"), ("a.f32", "<6f")])
def test_raw_rows(tmp_path, name, code):
    (tmp_path / name).write_bytes(struct.pack(code, 1, 2, 3, 4, 5, 6))
    s = Signal({"file": name, "rate_hz": 1, "column": 2, "columns": 3}, tmp_path)
    assert [s.at(0), s.at(1)] == [2, 5]


def test_noise_has_its_rms_and_repeats():
    a, b, c = (Signal({"noise": 5, "seed": k}) for k in (1, 1, 2))
    v = [a.at(i / 26667) for i in range(20000)]
    assert math.sqrt(sum(x * x for x in v) / len(v)) == pytest.approx(5, rel=0.03)      # 1/sqrt(2 * 16384) = 0.6 %
    assert abs(sum(v) / len(v)) < 4 * 5 / math.sqrt(16384)
    assert v[:50] == [b.at(i / 26667) for i in range(50)] != [c.at(i / 26667) for i in range(50)]
    assert a.at(1, salt=0) != a.at(1, salt=1)       # two axes with one seed are not the same


@pytest.mark.parametrize("spec, said", [
    ({"file": "none.csv", "rate_hz": 1}, "not found"), ({"file": "a.csv", "rate_hz": 1, "column": 3}, "no number in column 3"),
    ({"file": "a.bin", "rate_hz": 1}, "say its format"), ({"file": "a.i16", "rate_hz": 1, "columns": 2}, "not whole rows"),
    ({"sine": {"amp": 60000, "hz": 5}}, "outside"), ({"file": "a.csv"}, "rate_hz")])
def test_check_refuses(tmp_path, spec, said):
    (tmp_path / "a.csv").write_text("1,2\n3,4\n")
    (tmp_path / "a.bin").write_bytes(b"12")
    (tmp_path / "a.i16").write_bytes(b"12")
    problems = _inputs(load("iis3dwb").spec, {"x_mg": spec}, "set", tmp_path)
    assert len(problems) == 1 and said in problems[0]


def test_a_text_input_follows_nothing():
    assert "only a number" in _inputs(load("mfrc522").spec, {"card": {"noise": 1}}, "set", Path("."))[0]


def test_any_model_reads_the_value_of_the_moment():
    m = load("mcp3008")
    m.now = 5.0
    m.set_input("ch0_v", Signal({"sine": {"amp": 1, "hz": 1}, "offset": 1.5}))
    m.now = 5.25                                    # a quarter period after it was set
    assert m.follow() and m.inputs["ch0_v"] == pytest.approx(2.5)
    m.set_input("ch0_v", 1.0)
    m.now = 5.5
    assert not m.follow() and m.inputs["ch0_v"] == 1.0
