# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The SPI clock mode: a part answers only in the modes of its data sheet (bridge.py, line "M")."""
import socket

import pytest

from simora import model
from simora.bridge import SpiBusServer
from simora.stm32gen import load, spi_mode_bits, spi_rate


def late(data, bit=1):
    """Every bit one clock later; `bit` is on the line first."""
    n = int.from_bytes(bytes([bit]) + data) >> 1
    return (n & (1 << 8 * len(data)) - 1).to_bytes(len(data))


@pytest.fixture
def bus():
    srv = SpiBusServer([("flash", "PA4", model.load("w25q32")), ("rtd", "PB0", model.load("max31865"))], lambda: 0.0)
    f = socket.create_connection(("127.0.0.1", srv.port)).makefile("rw", newline="\n")

    def cycle(cs, hexes, mode=None):
        f.write("C PA4 1\nC PB0 1\n" + (f"M {mode}\n" if mode is not None else "") + f"C {cs} 0\nX {hexes}\n")
        f.flush()
        got = bytes.fromhex(f.readline().split(" L ")[0])
        f.write(f"C {cs} 1\n")
        f.flush()
        return got
    yield srv, cycle
    f.close()
    srv.close()


@pytest.mark.parametrize("mode", [None, 0, 3])
def test_the_flash_answers_in_its_modes(bus, mode):
    srv, cycle = bus
    assert cycle("PA4", "9F 00 00 00", mode)[1:] == bytes((0xEF, 0x40, 0x16)) and srv.by_cs["PA4"].wrong_mode is None


@pytest.mark.parametrize("mode", [1, 2])
def test_a_wrong_mode_makes_every_bit_late(bus, mode):
    srv, cycle = bus
    assert cycle("PA4", "9F 00 00 00", mode)[1:] != bytes((0xEF, 0x40, 0x16))
    p = srv.by_cs["PA4"]
    assert cycle("PA4", "9F 00 00 00", 0)[1:] == bytes((0xEF, 0x40, 0x16))   # the next cycle in a right mode is whole again
    assert p.wrong_mode == mode and p.trace[0][1].split(" > ")[0] == "T " + late(bytes((0x9F, 0, 0, 0))).hex(" ").upper()


def test_the_mode_is_a_matter_of_the_part(bus):
    srv, cycle = bus
    for mode, right in ((0, False), (1, True), (2, False), (3, True)):   # MAX31865: CPHA = 1
        cycle("PB0", "80 10", mode)
        assert (cycle("PB0", "00 00", mode)[1] == 0x10) == right, mode


def test_every_spi_model_says_its_modes():
    for name in ("ads1220", "max31865", "max31855", "max6675", "w25q32", "mcp3008", "mcp23s17", "mfrc522", "st7789", "sdcard", "w5500", "xpt2046"):
        modes = model.load(name).SPI_MODES
        assert modes and set(modes) <= {0, 1, 2, 3}, name


def test_where_the_mode_bits_are():
    assert spi_mode_bits("STM32F411CE", "spi1") == (0x40013000, 2, 1)
    assert spi_mode_bits("STM32H743ZI", "spi1") == (0x4001300C, 1 << 25, 1 << 24)
    assert spi_mode_bits("STM32F411CE", "spi9") is None


@pytest.mark.parametrize("hz, right", [(0, True), (5_000_000, True), (5_100_000, True), (6_000_000, False)])
def test_a_clock_above_the_data_sheets_makes_every_bit_late(bus, hz, right):   # MAX31865: 5 MHz, W25Q32: 133 MHz
    srv, cycle = bus
    cycle("PB0", "80 10", f"1 {hz}")
    assert (cycle("PB0", "00 00", f"1 {hz}")[1] == 0x10) == right
    assert cycle("PA4", "9F 00 00 00", f"0 {hz}")[1:] == bytes((0xEF, 0x40, 0x16))
    p = srv.by_cs["PB0"]
    assert (p.top_hz, p.too_fast) == (hz, None if right else hz)


def test_a_lenient_board_only_reports_the_clock(bus):
    srv, cycle = bus
    srv.by_cs["PB0"].model.strict = False
    cycle("PB0", "80 10", "1 16000000")
    assert cycle("PB0", "00 00", "1 16000000")[1] == 0x10 and srv.by_cs["PB0"].top_hz == 16_000_000


@pytest.mark.parametrize("chip, bus, cfgr, shift", [   # the reference manuals' RCC_CFGR offset and PPRE field of the unit's APB
    ("STM32F411CE", "spi1", 0x08, 13), ("STM32F411CE", "spi2", 0x08, 10), ("STM32F103C8", "spi1", 0x04, 11), ("STM32F103C8", "spi2", 0x04, 8),
    ("STM32G071RB", "spi1", 0x08, 12), ("STM32C071RB", "spi2", 0x08, 12), ("STM32L476RG", "spi1", 0x08, 11), ("STM32G474RE", "spi2", 0x08, 8),
    ("STM32F767ZI", "spi3", 0x08, 10)])
def test_where_the_clock_rate_comes_from(chip, bus, cfgr, shift):
    at = {p["name"]: p["address"] for p in load(chip)["peripherals"]}
    assert spi_rate(chip, bus) == ("stm32", at[bus.upper()], 3, at["RCC"] + cfgr, shift)


def test_the_h7_takes_pll1_q():
    at = {p["name"]: p["address"] for p in load("STM32H743ZI")["peripherals"]}
    assert spi_rate("STM32H743ZI", "spi1") == ("stm32h7", at["SPI1"] + 8, 28, at["RCC"] + 0x30, 0) and spi_rate("STM32H743ZI", "spi4") is None


def test_no_board_computes_faster_than_its_chip():
    from simora.stm32gen import CORE_DMIPS, cpu_mips
    assert [cpu_mips(f) for f in ("g0", "c0", "f1", "nrf52", "f4", "h7", None)] == [60, 45, 90, 80, 100, 100, 100]
    assert all(cpu_mips(f) <= d for f, d in CORE_DMIPS.items())
