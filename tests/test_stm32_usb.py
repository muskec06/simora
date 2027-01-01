# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
from simora.engines import renode
from simora.init import consoles
from simora.runexpect import setup_note
from simora.stm32gen import chips, clock_gates, load, usb_unit


def test_the_otg_unit_comes_from_the_chip_data():
    for chip in chips():
        names = {p["name"] for p in load(chip)["peripherals"]}
        assert (usb_unit(chip) is not None) == ("USB_OTG_FS" in names), chip
    address, irq, needs = usb_unit("STM32F411CE")
    assert (address, irq) == (0x50000000, 67)          # RM0383 tables 1 and 37
    assert needs == "DM:40020000,c00000,800000&40020024,f000,a000;DP:40020000,3000000,2000000&40020024,f0000,a0000"   # PA11, PA12: MODER 2, AF10
    assert "34,7,usb" in clock_gates("STM32F411CE", "usb: \n").split()       # RCC_AHB2ENR bit 7
    assert usb_unit("STM32F446RE")[1] == 67 and "usb" not in clock_gates("STM32F446RE", "usb_otg_hs: \n").split(",")


def test_init_listens_on_the_usb_unit_last():
    assert consoles({"platform": "stm32:STM32F411CE"})[-1] == "usb" and "usb" not in consoles({"platform": "stm32:STM32G071RB"})


def test_a_wrong_usb_clock_is_told_in_mhz():
    assert setup_note("a clock of 48 MHz not 180000 kHz").startswith("the USB unit's clock is 180 MHz")


def test_a_model_that_names_another_is_compiled_again_when_that_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert {"ClockTree.cs", "ChipSetup.cs"} <= {p.name for p in renode.models_used(renode.STM32_OTG)}
    text = renode.model_file(renode.STM32_OTG).read_text()
    assert "// with ClockTree.cs " in text and text.startswith(renode.STM32_OTG.read_text())
    assert renode.model_file(renode.CHIP_SETUP) == renode.CHIP_SETUP      # names no other
