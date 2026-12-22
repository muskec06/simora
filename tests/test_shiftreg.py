# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""74HC595 part (S3-09c). Expected values from TI's SN74HC595 function table: SRCLK rising shifts SER into QA,
RCLK rising copies the shift register to QA..QH."""
import pytest
from simora.shiftreg import ShiftReg


def clock_in(sr, value, msb_first=True, t=0.0):
    order = range(7, -1, -1) if msb_first else range(8)
    for i in order:
        sr.edge(t, "ser", value >> i & 1)
        sr.edge(t, "srclk", 1)
        sr.edge(t, "srclk", 0)
    return sr


def test_shift_then_latch():
    sr = clock_in(ShiftReg(), 0b10100101)
    assert sr.state()["q"] == 0 and sr.clocks == 8          # nothing on the outputs before RCLK rises
    sr.edge(0.0, "rclk", 1)
    assert sr.state()["bits"] == "10100101" and sr.latches == 1
    sr.edge(0.0, "rclk", 1)   # still high: not a new rising edge
    assert sr.latches == 1


def test_first_bit_shifted_ends_at_qh():
    sr = ShiftReg()
    sr.edge(0, "ser", 1); sr.edge(0, "srclk", 1); sr.edge(0, "srclk", 0)
    sr.edge(0, "ser", 0)
    for _ in range(7):
        sr.edge(0, "srclk", 1); sr.edge(0, "srclk", 0)
    sr.edge(0, "rclk", 1)
    assert sr.state()["bits"] == "10000000"   # QH..QA


def test_sevenseg_mapping_and_reversed_order():
    sr = clock_in(ShiftReg({"drives": "sevenseg"}), 0x4F)   # "3": a b c d g
    sr.edge(0, "rclk", 1)
    st = sr.state()
    assert (st["char"], st["segments"], st["dp"]) == ("3", "abcdg", False)
    bad = clock_in(ShiftReg({"drives": "sevenseg"}), 0x4F, msb_first=False)   # the broken twin's order
    bad.edge(0, "rclk", 1)
    assert bad.state()["bits"] == "11110010" and bad.state()["char"] != "3"


@pytest.mark.verino
def test_part_check_and_wiring():
    from simora import bom, gpioparts
    assert gpioparts.check({"name": "d", "type": "shift595", "pin": "GPIO1", "params": {"drives": "lamps"}}).endswith(
        "drives must be leds or sevenseg")
    assert gpioparts.roles({"type": "shift595"}) == ("shift595", {"ser": "out", "srclk": "out", "rclk": "out"})
    b = bom.bill("esp32c3", [{"name": "bar", "type": "shift595"}])
    wires = {(w["pin"], w["board"]) for w in b["wires"]}
    assert {("OE", "GND"), ("SRCLR", "3V3"), ("VCC", "3V3"), ("GND", "GND")} <= wires
    items = {i["item"]: i["qty"] for i in b["items"]}
    assert items["74HC595 shift register (DIP-16)"] == 1 and items["LED"] == 8 and items["resistor 330 ohm"] == 8


@pytest.mark.verino
def test_shift165_inputs_and_part():
    """74HC165 (TI SN74HC165): each input a switch to GND with a pull-up, so a closed switch reads 0 on its pin."""
    from simora import bom, gpioparts
    from simora.shiftreg import ShiftIn
    s = ShiftIn()
    assert s.data() == 0xFF and s.state() == {"closed": "", "levels": "11111111"}
    s.set("a", 1); s.set("h", 1)
    assert s.data() == 0b01111110 and s.state()["closed"] == "ah"
    s.set("byte", 90)
    assert s.state() == {"closed": "bdeg", "levels": "10100101"}
    import pytest
    with pytest.raises(KeyError):
        s.set("z", 1)
    assert gpioparts.roles({"type": "shift165"}) == ("shift165", {"sh_ld": "out", "clk": "out", "qh": "in"})
    b = bom.bill("esp32c3", [{"name": "keys", "type": "shift165"}])
    assert {("CLK_INH", "GND"), ("SER", "GND"), ("VCC", "3V3")} <= {(w["pin"], w["board"]) for w in b["wires"]}
    items = {i["item"]: i["qty"] for i in b["items"]}
    assert items["74HC165 shift register (DIP-16)"] == 1 and items["resistor 10 k"] == 8
