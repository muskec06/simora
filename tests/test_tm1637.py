# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""TM1637 part. Expected values from the Titan Micro TM1637 datasheet: start = DIO falls with CLK high, stop =
DIO rises with CLK high, bytes LSB first read on CLK rising, a ninth clock per byte for the ACK; 0x40 auto
increment, 0x44 fixed address, 0xC0 + grid, 0x80 | 0x08 on | pulse width."""
import pytest
from simora.tm1637 import Tm1637

FONT = {"0": 0x3F, "1": 0x06, "2": 0x5B, "3": 0x4F, "4": 0x66, "5": 0x6D, "6": 0x7D, "7": 0x07, "8": 0x7F, "9": 0x6F}


def frame(tm, *data, release_ack=True, lsb_first=True):
    tm.edge(0, "dio", 0)                       # start: CLK high
    tm.edge(0, "clk", 0)
    for b in data:
        for i in (range(8) if lsb_first else range(7, -1, -1)):
            tm.edge(0, "dio", b >> i & 1)
            tm.edge(0, "clk", 1)
            tm.edge(0, "clk", 0)
        if release_ack:                        # the ninth clock: DIO let go (the chip would pull it low)
            tm.edge(0, "dio", 1)
            tm.edge(0, "clk", 1)
            tm.edge(0, "clk", 0)
    tm.edge(0, "dio", 0)                       # stop
    tm.edge(0, "clk", 1)
    tm.edge(0, "dio", 1)
    return tm


def show(tm, text, on=0x8F, **kw):
    frame(tm, 0x40, **kw)
    frame(tm, 0xC0, *(FONT[c] for c in text), **kw)
    frame(tm, on, **kw)
    return tm


def test_auto_increment_and_display_on():
    st = show(Tm1637(), "1234").state()
    assert st["text"] == "1234" and st["on"] and st["duty"] == "14/16" and st["frames"] == 3 and st["bad_frames"] == 0


def test_off_until_display_control_and_brightness():
    tm = Tm1637()
    frame(tm, 0x40); frame(tm, 0xC0, FONT["8"])
    assert not tm.state()["on"]
    frame(tm, 0x88 | 2)
    assert tm.state()["on"] and tm.state()["duty"] == "4/16"
    frame(tm, 0x80)
    assert not tm.state()["on"]


def test_fixed_address_and_point():
    tm = Tm1637()
    frame(tm, 0x44)
    frame(tm, 0xC2, FONT["7"] | 0x80)
    frame(tm, 0x8F)
    st = tm.state()
    assert st["text"] == "  7. " and st["digits"][2] == {"segments": "abc.", "char": "7", "dp": True}


def test_broken_twins_show_garbage():
    assert show(Tm1637(), "1234", lsb_first=False).state()["text"] != "1234"   # MSB first
    assert show(Tm1637(), "1234", release_ack=False).state()["text"] != "1234"  # no ninth clock


@pytest.mark.verino
def test_part_check_and_wiring():
    from simora import bom, gpioparts
    assert gpioparts.roles({"type": "tm1637"}) == ("tm1637", {"clk": "out", "dio": "out"})
    assert gpioparts.check({"name": "d", "type": "tm1637", "pin": "GPIO1", "params": {"digits": 9}}).endswith("1..6 (the TM1637 has six grids)")
    b = bom.bill("esp32c3", [{"name": "clock", "type": "tm1637"}])
    assert {("CLK", "SIG"), ("DIO", "SIG"), ("VCC", "3V3"), ("GND", "GND")} <= {(w["pin"], w["net"]) for w in b["wires"]}
    assert {i["item"]: i["qty"] for i in b["items"]}["TM1637 4-digit LED display module"] == 1
