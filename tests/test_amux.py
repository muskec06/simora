# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Analog multiplexer part (simora/amux.py) and its checks; the engine side runs in spikes/amux."""
import pytest

from simora import amux, gpioparts
from simora.app import resolve_parts


def test_inputs_and_clipping():
    m = amux.Amux("amux16")
    assert m.inputs()[0] == "c0" and m.inputs()[-2] == "c15" and len(m.sel_roles()) == 4
    m.set("c3", 1.25)
    m.set("C15", 9)                                   # clipped to the 3.3 V rail
    assert m.volts[3] == 1.25 and m.volts[15] == 3.3
    m.set("all", -1)
    assert set(m.volts) == {0.0}
    assert len(amux.Amux("amux8").volts) == 8 and len(amux.Amux("amux8").sel_roles()) == 3


def test_roles_and_pin_check():
    assert gpioparts.roles({"name": "mx", "type": "amux8"})[1] == {"s0": "out", "s1": "out", "s2": "out", "sig": "adc"}
    assert gpioparts.check({"name": "mx", "type": "amux8", "pins": {"s0": "GPIO1"}})   # twin: pins missing


@pytest.mark.verino
def test_workbench_sig_on_an_adc_pin():
    w = resolve_parts("blackpill", [{"name": "mx", "type": "amux16"}])
    sig = next(x["board"] for x in w["wires"] if x["part"] == "mx" and x["pin"] == "SIG")
    assert sig[:2] in ("PA", "PB") and any(x["pin"] == "EN" and x["board"] == "GND" for x in w["wires"])
    with pytest.raises(ValueError):                   # twin: SIG given on a pin with no ADC
        resolve_parts("blackpill", [{"name": "mx", "type": "amux16", "pins": {"sig": "PB10"}}])
