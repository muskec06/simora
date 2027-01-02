# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The SAM D21 platform: part numbers, the generated platform, the pin table, what `simora check` says and how the model's files go into one."""
import re
from pathlib import Path

import pytest

from simora import samd21
from simora.check import check, service_uart
from simora.engines.renode import SAMD21, adc_channel, model_file
from simora.init import board_of, consoles, nearest
from simora.pinscan import samd21 as scan


@pytest.mark.parametrize("name, flash, ram, did", [("ATSAMD21G18A", 256, 32, 5), ("samd21j18a", 256, 32, 0), ("ATSAMD21E17A-AU", 128, 16, 0xB), ("SAMD21G15A", 32, 4, 8)])
def test_part_number_gives_memory_and_id(name, flash, ram, did):
    p = samd21.part(name)
    assert (p["flash"], p["ram"], p["did"] & 0xFF) == (flash * 1024, ram * 1024, did)


@pytest.mark.parametrize("name", ["STM32F411CE", "ATSAMD51J19A", "SAMD21", "ATSAMD21G19A", ""])
def test_other_names_are_no_part(name):
    assert samd21.part(name) is None and samd21.chip_of(name) == ""
    with pytest.raises(ValueError, match="not a part number"):
        samd21.generate(name)


def test_packages_have_the_pins_of_the_data_sheet():
    # table 2-1 of the data sheet: general purpose I/O pins; E: 26, G: 38, J: 52
    assert [len(samd21.part(f"ATSAMD21{p}18A")["pins"]) for p in "EGJ"] == [26, 38, 52]


def test_platform_units():
    text = samd21.generate("ATSAMD21G18A")
    at = [int(a, 16) for a in re.findall(r"@ sysbus (0x4\w+)", text)]
    assert len(at) == len(set(at)) and "size: 0x40000\n" in text and "size: 0x8000\n" in text
    assert "sercom5: Miscellaneous.SimoraSamSercom @ sysbus 0x42001c00\n    sys: sys\n    number: 5\n    IRQ -> nvic@14" in text
    assert "tcc2: Miscellaneous.SimoraSamTcc @ sysbus 0x42002800\n    sys: sys\n    number: 2\n    IRQ -> nvic@17" in text
    assert "tc5: Miscellaneous.SimoraSamTc @ sysbus 0x42003400\n    sys: sys\n    number: 5\n    IRQ -> nvic@20" in text and "tc7: Miscellaneous.SimoraSamMissing" in text
    small = samd21.generate("ATSAMD21E18A")
    assert "sercom5: Miscellaneous.SimoraSamMissing" in small and "SERCOM5" not in small and "PB22" not in small


def test_pins_of_an_arduino_zero():
    s = samd21.signals()
    assert s["SERCOM5.2"]["PB22"] == 3 and s["SERCOM3.0"]["PA22"] == 2 and s["SERCOM4.3"]["PB11"] == 3     # Serial's TX, SDA, SCK
    assert adc_channel("PA2", "samd21") == 0 and adc_channel("PB8", "samd21") == 2 and adc_channel("PA17", "samd21") is None


def scenario(tmp_path: Path, board: str = "", steps: str = "  - expect: {uart: x}\n", chip="ATSAMD21G18A", uart="sercom5"):
    (tmp_path / "f.elf").write_bytes(b"")
    p = tmp_path / "s.yaml"
    p.write_text(f'board: {{name: n, engine: renode, platform: "samd21:{chip}", uart: {uart}{board}}}\nfirmware: f.elf\nsteps:\n{steps}')
    return check(p)[2]


def test_check_names_what_is_missing(tmp_path):
    assert scenario(tmp_path, steps="  - drive: {PA27: 1}\n  - analog: {PA2: 1.0}\n") == []
    assert any("not a part number" in m for m in scenario(tmp_path, chip="ATSAMD21X18A"))
    assert any("not a UART" in m for m in scenario(tmp_path, uart="usart2"))
    assert any("not an analog input" in m for m in scenario(tmp_path, steps="  - analog: {PA17: 1.0}\n"))
    assert any("no such pin" in m for m in scenario(tmp_path, steps="  - drive: {PB0: 1}\n"))               # the 64-pin package has it
    assert any("not a pin of" in m for m in scenario(tmp_path, steps="  - drive: {PA29: 1}\n"))             # no package has it
    bme = ", parts: [{name: a, model: bme280, bus: %s, address: 0x76}]"
    assert scenario(tmp_path, bme % "sercom3") == [] and any("not a bus" in m for m in scenario(tmp_path, bme % "i2c1"))


def test_pins_above_15_are_the_samd21s_only(tmp_path):
    (tmp_path / "f.elf").write_bytes(b"")
    p = tmp_path / "s.yaml"
    p.write_text('board: {name: n, engine: renode, platform: "stm32:STM32F411CE", uart: usart1}\nfirmware: f.elf\nsteps:\n  - drive: {PA17: 1}\n')
    assert any("PA17" in m for m in check(p)[2])


def test_init_knows_the_board():
    board = board_of("samd21g18a")
    assert board == {"engine": "renode", "platform": "samd21:ATSAMD21G18A"} and consoles(board)[0] == "sercom5"
    assert nearest("ATSAMD11D14A") == "ATSAMD21G18A" and service_uart({**board, "uart": "sercom5"}, 0) == "sercom0"


def test_scan_reads_the_ports_and_the_sercom():
    regs = {0x41004400: [1 << 17], 0x41004400 + 0x80 + 0x40 + 20: [0x0101 << 16], 0x41004400 + 0x80 + 0x30 + 8: [0x33 << 24], 0x42001C00: [1 << 2 | 1 << 16 | 3 << 20]}

    class Engine:
        def registers(self, at, words):
            return regs.get(at, [0])
    assert scan(Engine()) == {"PA17": "output", "PB22": "SERCOM5 TX", "PB23": "SERCOM5 RX"}


def test_model_files_become_one():
    text = model_file(SAMD21).read_text()
    for name in ("Sys", "Port", "Eic", "Nvm", "Sercom", "Wdt", "Rtc"):
        assert len(re.findall(rf"class SimoraSam{name}\b", text)) == 1
