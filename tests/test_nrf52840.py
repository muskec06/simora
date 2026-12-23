# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""nRF52840 on Renode (phase 6/05): pin names and the platform file Simora loads."""
import re
from pathlib import Path

import pytest

from simora.check import check
from simora.engines.renode import adc_channel, gpio_ref, platform_copy
from simora.pins import parse

SPIKE = Path(__file__).parents[1] / "spikes" / "nrf52840"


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

clock: Miscellaneous.NRF_CLOCK @ sysbus 0x40000000
    -> nvic@0

spi2: SPI.NRF52840_SPI @ sysbus 0x40023000
    -> nvic@0x23

sysbus:
    init:
        ApplySVD @https://example.com/NRF52840.svd.gz
        Tag <0x10000000, 0x10000FFF> "FICR"
""", "nrf52840.repl", {})
    assert "http" not in text and "sysbus:" not in text and "Tag" not in text      # nothing is downloaded
    assert "uart0: UART.SimoraNrfUart @ sysbus 0x40002000\n    -> nvic@2" in text
    assert "uart1: UART.SimoraNrfUart @ sysbus 0x40028000\n    plain: false\n    -> nvic@40" in text   # UARTE1 has no UART
    assert "adc1: Analog.SimoraNrfSaadc @ sysbus 0x40007000\n    -> nvic@7" in text
    assert re.findall(r"pwm(\d): Timers\.SimoraNrfPwm @ sysbus (\w+)\n    -> nvic@(\d+)", text) == [
        ("0", "0x4001c000", "28"), ("1", "0x40021000", "33"), ("2", "0x40022000", "34"), ("3", "0x4002d000", "45")]
    for own in ("NRF52840_UART", "NRF52840_I2C", "NRF52840_SPI", "NRF_CLOCK"):                      # Simora's models in their place
        assert own not in text
    units = re.findall(r"(\w+): I2C\.SimoraNrfSerial @ sysbus (\w+)\n    spi: (\w+)\n(?:    \w+: \w+\n)+    -> nvic@(\d+)", text)
    assert units == [("i2c0", "0x40003000", "spi0", "3"), ("i2c1", "0x40004000", "spi1", "4"),
                     ("serial2", "0x40023000", "spi2", "35"), ("serial3", "0x4002f000", "spi3", "47")]
    addresses = re.findall(r"@ sysbus (\w+)", text)
    assert len(addresses) == len({int(a, 16) for a in addresses})


@pytest.mark.parametrize("pin, ain", [("P0.02", 0), ("P0.5", 3), ("P0.28", 4), ("P0.31", 7), ("P0.06", None), ("P1.02", None),
                                      ("PA0", None)])
def test_adc_inputs(pin, ain):
    assert adc_channel(pin, "nrf52") == ain


def test_analog_step_on_a_pin_without_adc(tmp_path):
    text = (SPIKE / "scenario.yaml").read_text()
    for pin, wrong in (("P0.03", False), ("P1.03", True)):
        (tmp_path / "s.yaml").write_text(text.replace("P0.03: 0.25", f"{pin}: 0.25"))
        assert any("not an ADC input of the nRF52840" in p for p in check(tmp_path / "s.yaml")[2]) == wrong


def test_probe_twin():
    good, bad = ((SPIKE / n).read_text().splitlines()[1:] for n in ("scenario.yaml", "scenario-fail.yaml"))
    assert [(a, b) for a, b in zip(good, bad, strict=True) if a != b] == [
        ("    - {name: bme280, model: bme280, bus: i2c0, address: 0x76}", "    - {name: bme280, model: bme280, bus: i2c0, address: 0x77}")]
    printed = set(re.findall(r'(?:result|say)\("(\w+)', (SPIKE / "main.c").read_text()))
    assert set(re.findall(r"uart: '(\w+) (?:ok|gap)", "\n".join(good))) <= printed
