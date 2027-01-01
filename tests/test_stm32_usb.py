# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
from simora.init import consoles
from simora.runexpect import setup_note
from simora.stm32gen import chips, clock_gates, generate, load, usb_unit


def test_the_otg_unit_comes_from_the_chip_data():
    for chip in chips():
        names = {p["name"] for p in load(chip)["peripherals"]}
        assert (usb_unit(chip) is not None) == bool({"USB_OTG_FS", "USB"} & names), chip
    kind, address, irq, needs = usb_unit("STM32F411CE")
    assert (kind, address, irq) == ("otg", 0x50000000, 67)          # RM0383 tables 1 and 37
    assert needs == "DM:40020000,c00000,800000&40020024,f000,a000;DP:40020000,3000000,2000000&40020024,f0000,a0000"   # PA11, PA12: MODER 2, AF10
    assert "34,7,usb" in clock_gates("STM32F411CE", "usb: \n").split()       # RCC_AHB2ENR bit 7
    assert usb_unit("STM32F103C8") == ("usb", 0x40005C00, 20, "")             # RM0008 tables 3 and 63: with CAN's receive interrupt
    text = generate("STM32F103C8")
    assert "stride: 2" in text and "usbRam: Memory.MappedMemory @ sysbus 0x40006000\n    size: 0x400" in text
    assert "IRQ -> nvicInput20@" in text[text.index("usb: "):text.index("usbRam: ")]
    assert "stride: 1" in generate("STM32G474RE") and "size: 0x800" in generate("STM32G0B1RE")


def test_init_listens_on_the_usb_unit_last():
    assert consoles({"platform": "stm32:STM32F411CE"})[-1] == "usb" and "usb" not in consoles({"platform": "stm32:STM32G071RB"})


def test_a_wrong_usb_clock_is_told_in_mhz():
    assert setup_note("a clock of 48 MHz not 180000 kHz").startswith("the USB unit's clock is 180 MHz")
