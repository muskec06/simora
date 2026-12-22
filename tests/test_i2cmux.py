# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""TCA9548A model, the router for parts behind it, the bridge's write-address question and the board checks."""
import socket

import pytest

from simora import model
from simora.app import resolve_parts
from simora.bridge import ModelServer
from simora.check import _muxes
from simora.i2cmux import serve


def test_tca9548a_switches_at_stop_and_keeps_the_last_byte():   # TI SCPS207 8.6
    m = model.load("tca9548a")
    assert m.i2c_read(1) == b"\x00" and m.active == 0              # power-up: all off
    m.i2c_write(bytes([0x01, 0x05]))
    assert m.i2c_read(1) == b"\x05" and m.active == 0              # not yet: the STOP switches
    m.i2c_stop()
    assert m.active == 0x05


def _pair():
    models = {"mux": model.load("tca9548a"), "a": model.load("sht3x"), "b": model.load("sht3x")}
    parts = [{"name": "a", "bus": "i2c0", "address": 0x44, "mux": {"part": "mux", "channel": 0}},
             {"name": "b", "bus": "i2c0", "address": 0x44, "mux": {"part": "mux", "channel": 3}}]
    return models, serve(parts, models, lambda: 0.0, ModelServer)


def _ask(port, *lines):
    with socket.create_connection(("127.0.0.1", port)) as s:
        f = s.makefile("rw")
        out = []
        for line in lines:
            f.write(line + "\n")
            f.flush()
            out.append(f.readline().strip())
        return out


def test_closed_channels_nack_writes_and_reads_over_the_bridge():
    models, kids = _pair()
    try:
        assert kids["a"].port == kids["b"].port                    # one bridge for the address
        assert _ask(kids["a"].port, "S", "A") == ["NACK", "NACK"]
        assert any("write refused" in l for _, l in kids["a"].trace)
        models["mux"].i2c_write(bytes([0x08]))
        models["mux"].i2c_stop()                                   # channel 3: b answers, a does not
        assert _ask(kids["a"].port, "S")[0] == "OK"
        _ask(kids["a"].port, "W F3 2D", "F")                       # SHT3x read status
        assert kids["b"].trace and not [l for _, l in kids["a"].trace if l.startswith("W")]
    finally:
        kids["a"].close()
        kids["b"].close()


def test_two_channels_on_at_one_address_answer_together():          # open-drain SDA: the AND of both
    models, kids = _pair()
    try:
        from simora.i2cmux import Router
        r = kids["a"].server.model
        assert isinstance(r, Router)
        models["mux"].i2c_write(bytes([0x09]))
        models["mux"].i2c_stop()
        models["a"].i2c_read = lambda n: bytes([0xF0]) * n
        models["b"].i2c_read = lambda n: bytes([0x3C]) * n
        assert r.i2c_read(2) == bytes([0x30, 0x30])
    finally:
        kids["a"].close()


def test_checks_name_the_conflicts():
    mux = {"name": "mux", "model": "tca9548a", "bus": "i2c0", "address": 0x70}
    a = {"name": "a", "model": "sht3x", "bus": "i2c0", "address": 0x44, "mux": {"part": "mux", "channel": 1}}
    assert _muxes([mux, a, dict(a, name="b", mux={"part": "mux", "channel": 2})]) == []
    assert "same channel" in _muxes([mux, a, dict(a, name="b")])[0]                       # twin: one channel
    assert "already a" in _muxes([mux, a, {"name": "c", "model": "sht3x", "bus": "i2c0", "address": 0x44}])[0]
    assert "not a tca9548a" in _muxes([dict(a, mux={"part": "nope", "channel": 0})])[0]


def test_workbench_pins_h_and_wires():
    w = resolve_parts("esp32c3", [{"name": "mux", "model": "tca9548a", "address": 0x70},
                                  {"name": "inside", "model": "sht3x", "address": 0x44, "mux": "mux.2"},
                                  {"name": "outside", "model": "sht3x", "address": 0x44, "mux": "mux.5"}])
    assert "constexpr uint8_t INSIDE_CH = 2;" in w["pins_h"] and "OUTSIDE_CH = 5" in w["pins_h"]
    sda = {x["part"]: x["board"] for x in w["wires"] if x["net"] == "SDA"}
    assert sda["inside"] == "mux SD2" and sda["mux"].startswith("GPIO")
    assert any("TCA9548A" in n for n in w["notes"])
    with pytest.raises(ValueError, match="same channel"):
        resolve_parts("esp32c3", [{"name": "mux", "model": "tca9548a", "address": 0x70},
                                  {"name": "a", "model": "sht3x", "address": 0x44, "mux": "mux.2"},
                                  {"name": "b", "model": "sht3x", "address": 0x44, "mux": "mux.2"}])
    with pytest.raises(ValueError, match="mux.2"):
        resolve_parts("esp32c3", [{"name": "a", "model": "sht3x", "address": 0x44, "mux": "2"}])


def test_line_changes_ride_on_the_bus_answer():       # the engine drives them on the same bus cycle
    m = model.load("pcf8574")
    srv = ModelServer(m, 0x21, lambda: 0.0)
    try:
        m.line_changes()                              # power-up level, driven by the runner
        m.set_input("pins", 0xFD)                     # P1 pressed between slices: the runner drives INT low
        assert dict(m.line_changes()) == {"int": 0}
        assert _ask(srv.port, "R 1") == ["FD"]        # twin: no line wired, no suffix (the slice loop drives it)
        assert dict(m.line_changes()) == {"int": 1}   # ... at the next slice
        m.set_input("pins", 0xFF)                     # released between slices: INT low again
        assert dict(m.line_changes()) == {"int": 0}
        srv.line_pins = {"int": "7"}
        assert _ask(srv.port, "R 1") == ["FF L 7 1"]  # the read releases INT inside the transfer
        assert _ask(srv.port, "R 1") == ["FF"]        # nothing changed this time
    finally:
        srv.close()
