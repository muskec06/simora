# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""nRF52840 on Renode (phase 6/05): pin names and the platform file Simora loads."""
import pytest

from simora.engines.renode import gpio_ref, platform_copy
from simora.pins import parse


@pytest.mark.parametrize("name, want", [("P0.00", ("nrf0", 0)), ("P0.31", ("nrf0", 31)), ("P1.02", ("nrf1", 2)),
                                        ("P1.15", ("nrf1", 15)), ("P0.7", ("nrf0", 7)), ("P0.32", None), ("P1.16", None),
                                        ("P2.01", None), ("PA3", ("A", 3))])
def test_pin_names(name, want):
    assert parse(name, "renode") == want
    if want and want[0].startswith("nrf"):
        assert gpio_ref(want[0]) == f"gpio{name[1]}" and parse(name, "qemu") is None


def test_platform_file():
    text = platform_copy("""uart0: UART.NRF52840_UART @ sysbus 0x40002000
    easyDMA: true
    -> nvic@2

uart1: UART.NRF52840_UART @ sysbus 0x40028000
    easyDMA: true
    -> nvic@40

twi0: I2C.NRF52840_I2C @ sysbus 0x40003000
    -> nvic@0x3

spi2: SPI.NRF52840_SPI @ sysbus 0x40023000
    -> nvic@0x23

sysbus:
    init:
        ApplySVD @https://example.com/NRF52840.svd.gz
        Tag <0x10000000, 0x10000FFF> "FICR"
""", "nrf52840.repl", {})
    assert "http" not in text and "Tag <0x10000000" in text          # nothing is downloaded, the tags stay
    assert "0x40002000\n    easyDMA: false" in text and "0x40028000\n    easyDMA: true" in text
    assert "\ni2c0: I2C.NRF52840_I2C" in text and "0x40023000\n    easyDMA: true\n    -> nvic@0x23" in text
