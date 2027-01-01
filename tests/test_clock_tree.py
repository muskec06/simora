# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The clocks an STM32's firmware sets (engines/ClockTree.cs): what the platform tells the model, and what the report says. The arithmetic itself runs
in Renode: spikes/own-stm32, eight families with CubeMX's set-up, none, and Arduino's."""
import re
from pathlib import Path

import pytest

from simora.check import check
from simora.engines.renode import clock_report
from simora.stm32gen import chips, clock_tree, crystal_hz, generate, i2c_rate, load

NOTHING = {"systick_hz": None, "timer_hz": None, "timer_hz_apb2": None, "hse_hz": None}


@pytest.mark.parametrize("chip", chips())
def test_every_timer_and_uart_has_its_bus(chip):
    platform = generate(chip)
    units = dict(u.split(":") for u in clock_tree(chip, platform).split())
    made = {n for n in re.findall(r"(?m)^(\w+): (?:Timers\.SimoraStm32Timer|UART\.(?!SimoraStm32Usb))", platform)}   # USB has 48 MHz of its own
    assert made <= set(units)
    one_bus = load(chip)["family"] in ("STM32G0", "STM32C0")
    assert units["timer1"] == ("1" if one_bus else "2") and units["timer3" if "timer3" in units else "timer2"] == "1"


def test_a_needless_key_and_a_difference_are_named():
    told = {**NOTHING, "systick_hz": 100_000_000, "timer_hz": 50_000_000, "timer_hz_apb2": 100_000_000}
    assert "systick_hz and timer_hz and timer_hz_apb2: the firmware sets the same" in clock_report(100_000_000, 50_000_000, 100_000_000, 0, 8_000_000, told)["note"]
    note = clock_report(16_000_000, 16_000_000, 16_000_000, 0, 8_000_000, told)["note"]
    assert "systick_hz 100 MHz, the firmware set 16 MHz" in note and "timer_hz 50 MHz" in note


def test_a_guessed_crystal_is_said():
    assert "taken as 25 MHz" in clock_report(96_000_000, 96_000_000, 96_000_000, 1, crystal_hz("STM32F411CE"), NOTHING)["note"]
    assert "note" not in clock_report(96_000_000, 96_000_000, 96_000_000, 1, 25_000_000, {**NOTHING, "hse_hz": 25_000_000})
    assert "note" not in clock_report(16_000_000, 16_000_000, 16_000_000, 0, 25_000_000, NOTHING)   # the HSI needs no crystal


def test_an_i2c_unit_without_a_told_clock_asks_the_clock_tree():
    assert i2c_rate("STM32G071RB", "i2c2", 0)[1::3] == (0, 2)
    assert i2c_rate("STM32G071RB", "i2c2", 64_000_000)[1] == 64_000_000


def test_the_crystal_is_a_key_of_renode_boards(tmp_path):
    sc = tmp_path / "s.yaml"
    text = "board: {name: x, engine: %s, hse_hz: 8000000}\nfirmware: f.elf\nsteps:\n  - expect: {uart: x}\n"
    sc.write_text(text % "qemu, machine: esp32")
    assert any("hse_hz" in p for p in check(sc)[2])
    sc.write_text(text % '"renode", platform: "stm32:STM32F411CE", uart: usart1')
    assert not any("hse_hz" in p for p in check(sc)[2])


def test_no_stm32_scenario_fixes_the_clocks_without_a_reason():
    fixed = re.compile(r"(?m)^  (?:systick_hz|timer_hz|timer_hz_apb2): .*$")
    for f in sorted((Path(__file__).parents[1] / "spikes").glob("*/sim/*.yaml")):
        keys = fixed.findall(f.read_text())
        assert not keys or any("#" in k for k in keys), f
