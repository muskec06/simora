# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Inputs that follow a signal (simora/signals.py) and what the check says about one that cannot work."""
import math
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from simora.check import input_problems, analog_signal_problems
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
    problems = input_problems(load("iis3dwb").spec, {"x_mg": spec}, "set", tmp_path)
    assert len(problems) == 1 and said in problems[0]


def test_a_text_input_follows_nothing():
    assert "only a number" in input_problems(load("mfrc522").spec, {"card": {"noise": 1}}, "set", Path("."))[0]


def test_any_model_reads_the_value_of_the_moment():
    m = load("mcp3008")
    m.now = 5.0
    m.set_input("ch0_v", Signal({"sine": {"amp": 1, "hz": 1}, "offset": 1.5}))
    m.now = 5.25                                    # a quarter period after it was set
    assert m.follow() and m.inputs["ch0_v"] == pytest.approx(2.5)
    m.set_input("ch0_v", 1.0)
    m.now = 5.5
    assert not m.follow() and m.inputs["ch0_v"] == 1.0


SPECS = [{"offset": 1.5, "sine": [{"amp": 1, "hz": 50}, {"amp": 0.3, "hz": 150, "phase_deg": 40}]}, {"offset": 1, "noise": 0.05, "seed": 3},
         {"file": "a.csv", "rate_hz": 1000, "scale": 0.1, "offset": 0.2}, {"file": "a.csv", "rate_hz": 1000, "scale": 0.1, "repeat": True, "noise": 0.01}]


def test_qemu_works_out_the_same_volts(tmp_path):
    """The function of patch 0023, compiled alone, against Signal.at: the file a scenario's signal is handed over in, and the sum."""
    if not (cc := shutil.which("cc") or shutil.which("gcc")):
        pytest.skip("no C compiler")
    text = (Path(__file__).parents[1] / "simora/engines/qemu-patches/0023-analog-signal.patch").read_text()
    body = "\n".join(ln[1:] for ln in text.splitlines() if ln.startswith("+"))
    start = body.index("static int tz_signal_mv(")
    body = body[start:body.index("\n}\n", start) + 3]
    (tmp_path / "a.c").write_text("""#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define CLAMP(x, l, h) MIN(MAX(x, l), h)
""" + body + """
int main(int n, char **a) {
    static double d[40000];
    FILE *f = fopen(a[1], "rb");
    fread(d, 8, 40000, f);
    for (int i = 2; i < n; i++) printf("%d\\n", tz_signal_mv(d, atoll(a[i])));
}
""")
    subprocess.run([cc, "-o", tmp_path / "a", tmp_path / "a.c", "-lm"], check=True, capture_output=True)
    (tmp_path / "a.csv").write_text("1\n5\n9\n14\n")
    began, times = 250_000_000, [250_000_000 + k * 19_531 for k in range(1500)]
    for spec in SPECS:
        s = Signal(spec, tmp_path)
        s.save(tmp_path / "s", began, 7)
        out = subprocess.run([tmp_path / "a", tmp_path / "s", *map(str, times)], check=True, capture_output=True, text=True).stdout.split()
        assert [int(v) for v in out] == pytest.approx([1000 * s.at((t - began) / 1e9, 7) for t in times], abs=0.51)


@pytest.mark.parametrize("spec, engine, says", [
    ({"sine": {"amp": 1, "hz": 50}, "offset": 1.5}, "qemu", None),
    ({"sine": {"amp": 1, "hz": 50}, "offset": 0.5}, "renode", "from -0.5 to 1.5 V"),
    ({"sine": {"amp": 1, "hz": 50}, "offset": 1.5}, "esp-emu", "one voltage at a time"),
    ({"file": "no.csv", "rate_hz": 10}, "qemu", "not found")])
def test_what_the_check_says_of_an_adc_pin(tmp_path, spec, engine, says):
    problems = analog_signal_problems(spec, tmp_path, engine)
    assert problems == [] if says is None else says in problems[0]


def _live(tmp_path, engine="qemu"):
    """A session without an engine: what follow() gets, and what the client hears."""
    import queue

    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    s.inputs, s.out, sent, calls = queue.Queue(), tmp_path, [], []
    s.emit, s._world, s.gpio = sent.append, {}, {"knob": {"type": "pot", "pin": "GPIO1"}, "key": {"type": "button", "pin": "GPIO2"}}
    m = load("lis3dh")
    eng = type("E", (), {"analog_events": [], "follow": lambda _, *a: calls.append(a), "analog": lambda _, *a: calls.append(a)})()
    part = type("P", (), {"set_input": lambda _, k, v: m.set_input(k, v)})()
    s.run = type("R", (), {"vt": 12.0, "t0": 10.0, "board": {"engine": engine}, "models": {"acc": m}, "parts": {"acc": part}, "engine": eng})()
    return s, sent, calls, m


def test_a_live_session_follows_what_the_client_sends(tmp_path):
    s, sent, calls, m = _live(tmp_path)
    s.feed("knob", {"csv": "volts\n0.5\n1.5\n", "rate_hz": 100, "repeat": True})
    s.feed("acc", {"sine": {"amp": 100, "hz": 1}}, "x_mg")
    s._apply_inputs()
    pin, signal, since = calls[0]
    assert (pin, since, list(signal.samples)) == ("GPIO1", 2.0, [0.5, 1.5])   # the engine counts from its own start
    assert sent[0]["part"] == "knob" and sent[0]["volts"] == 1.0 and "2 samples at 100 Hz" in sent[0]["signal"]
    assert sent[1]["signal"] == "100@1Hz" and "x_mg" in m.signals
    # meter and scope: the signal's own steps, not its mean
    v = [x for p, x, t in s._signal_events([("GPIO1", 1.0, 12.0), ("GPIO1", 0.2, 11.0)], 11.5, 12.02)]
    assert v[0] == 0.2 and set(v[1:]) == {0.5, 1.5}
    s.world("GPIO1", "analog", "GPIO1", 0.7)                      # a value ends it
    assert s._signal_events([("GPIO1", 0.7, 12.0)], 12.0, 12.1) == [("GPIO1", 0.7, 12.0)]


@pytest.mark.parametrize("args, says", [
    (("knob", {"sine": {"amp": 3, "hz": 1}}), "outside 0..3.6 V"),
    (("knob", {"file": "/etc/passwd", "rate_hz": 1}), "not a file name"),
    (("knob", {"csv": "a\nb\n", "rate_hz": 1}), "no number"),
    (("knob", {"csv": "1\n2\n"}), "rate_hz"),
    (("knob", {"sine": {"amp": "x", "hz": 1}}), "signal.sine"),
    (("knob", {"offset": 1}), "needs sine"),
    (("knob", 5), "object"),
    (("key", {"noise": 0.1}), "a signal goes to"),
    (("gone", {"noise": 0.1}, "x_mg"), "no part"),
    (("acc", {"noise": 1}, "speed"), "no input"),
    (("acc", {"sine": {"amp": 1e9, "hz": 1}}, "x_mg"), "outside"),
])
def test_a_wrong_signal_is_refused_in_a_sentence(tmp_path, args, says):
    s, *_ = _live(tmp_path)
    with pytest.raises(ValueError, match=says):
        s.feed(*args)
    assert s.inputs.empty()


def test_esp_emulator_refuses_a_signal_on_a_pin_of_a_live_session(tmp_path):
    s, *_ = _live(tmp_path, "esp-emu")
    with pytest.raises(ValueError, match="one voltage at a time"):
        s.feed("knob", {"noise": 0.1})
