# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What a failed step tells somebody who does not know Simora (phase-31/05): each case stopped one of the three trials."""
from types import SimpleNamespace

from simora.check import schema_problems
from simora.model import load
from simora.runexpect import Expectations


def run(lines, parts=None, models=None):
    r = Expectations.__new__(Expectations)
    r.uart, r.parts, r.models, r._uart_mark, r.board = list(enumerate(lines)), parts or {}, models or {}, 0, {"uart": "uart0"}
    return r


def test_lines_of_one_burst_are_found_by_steps_in_a_row():
    r = run(["START", "ID = 68", "END", "ID = 68"])
    assert r._expect({"uart": "START"}, 0, 0)[0] and r._uart_at == 1
    assert r._expect({"uart": "ID"}, r._uart_at, 0)[0] and r._uart_at == 2
    assert not r._expect({"uart": "START"}, r._uart_at, 0)[0]   # twin: a line before the step does not count


def test_a_line_that_came_too_early_is_not_called_missing():
    r = run(["START", "ID = 68", "END"])
    r._uart_mark = 3
    assert "came at 1.000 s, before this step" in r._hint_of({"uart": r"ID = 68\b"})
    assert r"'ID = 71\b' not seen" in r._hint_of({"uart": r"ID = 71\b"})


def test_a_part_that_nobody_asked_is_named_with_its_other_address():
    m = load("bme280")
    quiet = SimpleNamespace(trace=[], address=0x76, model=m)
    assert "0x76" in run([], {"air": quiet}).silent_parts()[0] and "0x77" in run([], {"air": quiet}).silent_parts()[0]
    quiet.trace.append((0.1, "R 76 D0 > 60"))
    assert run([], {"air": quiet}).silent_parts() == []


def test_a_firmware_that_stops_itself_is_named():
    lines = ["rst:0x1 (POWERON)", "ESP_ERROR_CHECK failed: esp_err_t 0x108", "rst:0xc (RTC_SW_CPU_RST)"]
    assert "started 2 times" in run(lines).restarts()[0] and run(lines[:1]).restarts() == []


def test_a_bme280_read_before_its_first_result_is_told():
    m = load("bme280")
    m.now = 0.0
    m.on_write(m.reg_addr["ctrl_meas"], 0x27)   # once each: 1.25 + 2.3 + 2.875 ms, humidity off
    m.now = 0.0065
    m.on_read(m.reg_addr["data"])
    assert not m.early
    m = load("bme280")
    m.now = 0.0
    m.on_write(m.reg_addr["ctrl_meas"], 0x27)
    m.now = 0.004
    m.on_read(m.reg_addr["data"])
    assert "4.0 ms" in m.early and "6.4 ms" in m.early


def test_an_unknown_key_is_answered_with_the_known_ones():
    board = {"name": "b", "engine": "qemu", "machine": "esp32c3"}
    said = " ".join(schema_problems({"board": board, "firmware": "a", "steps": [{"expect": {"uart": "x", "bogus": 1}}]}, "scenario"))
    assert "known: " in said and "within" in said


def test_software_spi_is_refused_by_name(tmp_path):
    from simora.check import check
    f = tmp_path / "s.yaml"
    (tmp_path / "a.elf").write_bytes(b"")
    text = "board: {name: b, engine: qemu, machine: esp32s3, parts: [{name: tc, model: max31855, bus: spi2, cs: GPIO4%s}]}\nfirmware: a.elf\nsteps: [{expect: {uart: x}}]\n"
    f.write_text(text % ", pin: GPIO3")
    assert "drives by hand" in " ".join(check(f)[2])
    f.write_text(text % "")
    assert "by hand" not in " ".join(check(f)[2])
