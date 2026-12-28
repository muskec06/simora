# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The Nuvoton M031/M032 platform: part numbers, the generated platform, the pin table and what `simora check` says."""
import re
from pathlib import Path

import pytest

from simora import numicro
from simora.check import check, service_uart


@pytest.mark.parametrize("name, flash, ram, pll", [("M032SE3AE", 128, 16, True), ("m031fb0ae", 16, 2, False), ("M031LD2AE", 64, 8, True), ("M032KIAAE", 512, 96, True)])
def test_part_number_gives_the_memory(name, flash, ram, pll):
    p = numicro.part(name)
    assert (p["flash"], p["ram"], p["pll"]) == (flash * 1024, ram * 1024, pll)


@pytest.mark.parametrize("name", ["STM32F411CE", "M480SIDAE", "M032", "M032SX3AE", ""])
def test_other_names_are_no_part(name):
    assert numicro.part(name) is None
    with pytest.raises(ValueError, match="not a part number"):
        numicro.generate(name)


def test_platform_has_the_memory_and_shared_interrupts():
    text = numicro.generate("M032SE3AE")
    assert "size: 0x20000\n" in text and "size: 0x4000\n" in text
    units = re.findall(r"^(\w+): ", text, re.M)
    assert len(units) == len(set(units))
    # UART0 and UART2 share line 12 (M031Series.h: UART02_IRQn), so each has an input of one combiner
    inputs = re.findall(r"IRQ -> nvicInput12@(\d)", text)
    assert sorted(inputs) == ["0", "1"] and re.search(r"nvicInput12: .*\n    numberOfInputs: 2\n    -> nvic@12", text)


def test_units_do_not_overlap():
    text = numicro.generate("M032SE3AE")
    at = sorted(int(a, 16) for a in re.findall(r"@ sysbus (0x4\w+)", text))
    assert len(at) == len(set(at))


def test_pin_table():
    s = numicro.signals()
    assert s["UART0_TXD"]["PB13"] == 6 and s["UART0_RXD"]["PB12"] == 6      # the pins of the NuMaker boards' console
    assert all(0 < n < 16 and re.fullmatch(r"P[A-H]\d+", p) for where in s.values() for p, n in where.items())


def scenario(tmp_path: Path, board: str = "", steps: str = "  - expect: {uart: x}\n", chip="M032SE3AE"):
    (tmp_path / "f.elf").write_bytes(b"")
    p = tmp_path / "s.yaml"
    p.write_text(f'board: {{name: n, engine: renode, platform: "numicro:{chip}", uart: uart0{board}}}\nfirmware: f.elf\nsteps:\n{steps}')
    return check(p)[2]


def test_check_names_what_is_missing(tmp_path):
    assert not [m for m in scenario(tmp_path) if "platform" in m]
    assert any("not a part number" in m for m in scenario(tmp_path, chip="M999"))
    assert any("ADC" in m and "not modelled yet" in m for m in scenario(tmp_path, steps="  - analog: {PB0: 1.0}\n"))


def test_services_use_the_uart_by_its_number():
    assert service_uart({"platform": "numicro:M032SE3AE", "uart": "uart4"}, 1) == "uart1"
