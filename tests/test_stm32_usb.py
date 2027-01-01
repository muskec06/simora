# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
from pathlib import Path

from simora.engines import renode
from simora.engines.renode import Renode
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


def test_a_unit_whose_clock_is_off_is_named_by_a_write_that_matters(tmp_path):
    log, line = tmp_path / "renode.log", "[06:16:35.4109]  [WARNING] sysbus: Tried to write a locked peripheral: simora.%s. Address 0x40012408, value %s\n"
    for lines, told in (((("adc1", "0x0"),), []), ((("adc1", "0x0"), ("i2c1", "0x400")), [("i2c1", "clock")]), ((("adc1", "0x0 (2)"), ("adc1", "0x1")), [("adc1", "clock")]),
                        ((("usb", "0x2"),), [("usb", "clock")])):
        log.write_text("".join(line % x for x in lines))
        engine = Renode.__new__(Renode)
        engine._log_path = log
        assert engine.setup_faults() == told
    log.write_text(line % ("usb", "0x2") + "[06:16:36.0]  [INFO] usb: Simora: USB: the computer resets the bus\n")   # the start of an Arduino program touches the unit too early
    assert engine.setup_faults() == []


def test_a_second_read_hook_on_the_rcc_keeps_the_reset_flags():
    """Renode keeps one read hook per unit, the last one set: ClockTree.cs took the place of the reset flags, and every restart of an STM32F4 looked like a power-on."""
    engines = Path(renode.__file__).parent
    hooked = {p.name: p.read_text() for p in engines.glob("*.cs") if "SetHookAfterPeripheralRead<uint>(rcc" in p.read_text()}
    assert "Stm32Iwdg.cs" in hooked and "public uint RccRead(long offset, uint value)" in hooked.pop("Stm32Iwdg.cs")
    assert hooked and all('"RccRead"' in text for text in hooked.values())
