# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""XPT2046 model against the data sheet's control byte, clock counts, PENIRQ and pressure equation."""
import pytest

from simora import model
from simora.check import input_problems

X, Y, Z1, Z2 = 0xD0, 0x90, 0xB0, 0xC0


def chip(pen="", ohm=500, noise=0):
    m = model.load("xpt2046")
    for k, v in (("contact_ohm", ohm), ("noise", noise), ("pen", pen)):
        m.set_input(k, v)
    return m


def transfer(m, *tx):
    m.spi_select()
    rx = [m.spi_exchange(b) for b in tx]
    m.spi_deselect()
    return rx


def one(m, control):
    a, b, c = transfer(m, control, 0, 0)
    assert a == 0 and not b & 0x80 and not c & 7      # BUSY clock, 12 bits, zero filled (figure 12)
    return (b << 8 | c) >> 3


def bits(m, text):
    m.spi_select()
    return "".join(str(m.clock(int(c))) for c in text)


@pytest.mark.parametrize("pen, x, y", [("0,0", 0.08, 0.92), ("100,100", 0.92, 0.08), ("25,75", 0.29, 0.29)])
def test_position_is_the_share_of_the_plate(pen, x, y):
    m = chip(pen)
    assert one(m, X) == round(x * 4096) and one(m, Y) == round(y * 4096)


def test_pressure_equation_gives_the_contact_resistance():
    for ohm in (100, 500, 3000):
        m = chip("40,60", ohm)
        x, z1, z2 = one(m, X), one(m, Z1), one(m, Z2)
        assert 350 * x / 4096 * (z2 / z1 - 1) == pytest.approx(ohm, rel=0.02)      # equation (3)


def test_no_touch_no_current():
    m = chip()
    assert one(m, Z1) == 0 and one(m, Z2) == 4095


def test_16_and_15_clocks_per_conversion_and_8_bits():
    m = chip("25,75")
    want = one(m, X)
    r = transfer(m, X | 1, 0, X | 1, 0, X, 0, 0)
    assert [(r[i] << 8 | r[i + 1]) >> 3 for i in (1, 3, 5)] == [want] * 3
    x = f"{X:08b}"
    got = bits(m, (x + "0" * 7) * 3)                        # figure 16: a start every 15th clock
    assert [got[9 + 15 * i:21 + 15 * i] for i in range(2)] == [f"{want:012b}"] * 2
    got = bits(m, (f"{X | 8:08b}" + "000") * 3)             # 8 bits: every 11th
    assert [got[9 + 11 * i:17 + 11 * i] for i in range(2)] == [f"{want >> 4:08b}"] * 2


def test_leading_zeros_are_ignored_and_deselect_ends_a_conversion():
    m = chip("25,75")
    want = one(m, X)
    assert bits(m, "000" + f"{X:08b}" + "0" * 13)[12:] == f"{want:012b}"
    transfer(m, X)
    assert transfer(m, 0, 0) == [0, 0]


def test_single_ended_loses_the_switches_drop():
    m = chip("100,0")
    assert one(m, X | 4) == round((6 + 0.92 * 350) / 361 * 4096) < one(m, X)


def test_penirq():
    m = chip()
    assert m.lines["penirq"] == 1
    m.set_input("pen", "50,50")
    assert m.lines["penirq"] == 0
    m.set_input("contact_ohm", 25000)                       # more than 21 kilohms: not a sure low
    assert m.lines["penirq"] == 1
    m.set_input("contact_ohm", 500)
    transfer(m, X | 1, 0, 0)                                # PD0 = 1: off until a control byte with PD0 = 0
    assert m.lines["penirq"] == 1
    transfer(m, X, 0, 0)
    assert m.lines["penirq"] == 0
    m.set_input("pen", "")
    m.spi_select()
    levels = [(m.clock(int(b)), m.lines["penirq"])[1] for b in f"{X:08b}" + "0" * 16]
    assert levels == [1] * 4 + [0] * 15 + [1] * 5           # low from the address to the end of the conversion
    m.spi_select()
    assert [(m.clock(int(b)), m.lines["penirq"])[1] for b in f"{0xA4:08b}" + "0" * 16] == [1] * 24     # VBAT


def test_noise_is_bounded_and_repeats():
    a, b = chip("25,75", noise=20), chip("25,75", noise=20)
    va, vb = [one(a, X) for _ in range(50)], [one(b, X) for _ in range(50)]
    assert va == vb and len(set(va)) > 5 and all(abs(v - 0.29 * 4096) <= 21 for v in va)


def test_pen_input_is_checked():
    spec = model.load("xpt2046").spec
    for bad in ("50", "50,101", "-1,5", "a,b", "1,2,3", "nan,5", 50):
        with pytest.raises(ValueError):
            model.load("xpt2046").set_input("pen", bad)
        assert len(input_problems(spec, {"pen": bad}, "x")) == 1
    assert input_problems(spec, {"pen": "12.5, 100"}, "x") == [] == input_problems(spec, {"pen": ""}, "x")
