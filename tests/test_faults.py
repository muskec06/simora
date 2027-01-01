# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Parts that fail (simora/faults.py): what the bus sees, and what is left when the part is back."""
import threading

import pytest
import yaml

from simora.check import check
from simora.faults import fail, set_fault, holds
from simora.model import catalog, load


def crc8(data):   # Sensirion: 0x31, init 0xFF
    c = 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c << 1 ^ 0x31 if c & 0x80 else c << 1) & 0xFF
    return c


def sht(m):
    m.i2c_write(b"\xfd")
    m.now += 0.01
    return m.i2c_read(6)


def test_an_unplugged_i2c_part_does_not_answer_and_starts_from_power_up_when_it_is_back():
    m = load("lsm6dso")
    m.i2c_write(bytes([0x10, 0x60]))
    set_fault(m, "unplugged")
    assert m.i2c_write_nack() and m.i2c_read_nack() and m.i2c_read(3) == b"\xff\xff\xff"
    m.i2c_write(bytes([0x10, 0x50]))   # lost
    set_fault(m, "none")
    assert not m.i2c_write_nack()
    m.i2c_write(bytes([0x10]))
    assert m.i2c_read(1) == b"\0"


def test_a_noisy_part_inverts_one_bit_of_each_read():
    m = load("sht4x")
    m.set_input("temperature_c", 23.5)
    good = sht(m)
    assert crc8(good[:2]) == good[2] and crc8(good[3:5]) == good[5]
    set_fault(m, "noisy")
    for _ in range(100):   # every place of the answer: the CRC finds each one
        bad = sht(m)
        assert sum((a ^ b).bit_count() for a, b in zip(good, bad)) == 1
        assert crc8(bad[:2]) != bad[2] or crc8(bad[3:5]) != bad[5]
    set_fault(m, "none")
    assert sht(m) == good


def test_spi_part_unplugged_and_noisy():
    m = load("max31855")
    m.set_input("thermocouple_c", 100)

    def frame():
        m.spi_select()
        out = bytes(m.spi_exchange(0) for _ in range(4))
        m.spi_deselect()
        return out
    good = frame()
    set_fault(m, "unplugged")
    assert frame() == b"\xff" * 4
    set_fault(m, "noisy")
    bad = frame()
    assert bad != good and bad[0] == good[0] and bad[2:] == good[2:]
    set_fault(m, "none")
    assert frame() == good   # the input outlived the fault


def test_memories_and_the_battery_clock_keep_their_content():
    e = load("eeprom_24lc256")
    e.i2c_write(b"\0\x10hello")
    e.now += 0.01   # the write cycle ends first
    set_fault(e, "unplugged")
    set_fault(e, "none")
    e.now += 1
    e.i2c_write(b"\0\x10")
    assert e.i2c_read(5) == b"hello"
    f = load("w25q32")
    f.mem[0] = bytearray(b"\x42" * 4096)
    f.power_cycle()
    assert f.read_byte(5) == 0x42
    c = load("ds3231")
    c.i2c_write(bytes([0, 0x30, 0x15, 0x10, 1, 0x24, 0x12, 0x26]))
    c.now += 60
    c.power_cycle()
    c.i2c_write(b"\0")
    assert c.i2c_read(3) == bytes([0x30, 0x16, 0x10])
    d = load("mcp4725")
    d.eeprom = d.dac = 0x123
    d.dac = 0x800
    d.power_cycle()
    assert d.dac == 0x123


@pytest.mark.parametrize("name", [m["name"] for m in catalog() if any(b in str(m["bus"]) for b in ("i2c", "spi"))])
def test_every_bus_model_takes_every_fault(name):
    m = load(name)
    for mode in ("unplugged", "noisy", "none", "stuck", "noisy", "unplugged", "none"):
        set_fault(m, mode)
        m.i2c_write(b"\0")
        m.i2c_read(2)
        m.spi_select()
        m.spi_exchange(0)
        m.spi_exchange(0)
        m.spi_deselect()
        m.tick()
    assert not set(m.__dict__) & {"i2c_read", "spi_exchange", "tick"}
    with pytest.raises(ValueError):
        set_fault(m, "broken")


def test_the_checker_knows_which_parts_can_fail(tmp_path):
    sc = {"board": {"name": "x", "engine": "qemu", "machine": "esp32c3", "parts": [
        {"name": "rh", "model": "sht4x", "bus": "i2c0", "address": 0x44}, {"name": "room", "model": "dht22", "bus": "pin", "pin": "GPIO3"}]},
        "firmware": "x.elf", "steps": [{"fault": {"rh": "unplugged"}}, {"fault": {"room": "unplugged"}}, {"fault": {"moon": "none"}}]}
    (tmp_path / "s.yaml").write_text(yaml.safe_dump(sc))
    problems = "\n".join(map(str, check(tmp_path / "s.yaml")[2]))
    assert "steps[0]" not in problems and "steps[1].fault.room: only parts on an I2C or SPI bus" in problems and "steps[2].fault.moon: no part" in problems


class Board:   # what fail() needs of a run
    def __init__(self):
        part = {"rh": ("sht4x", "i2c1"), "tc": ("max31855", "spi1")}
        self.board = {"parts": [{"name": n, "model": m, "bus": b} for n, (m, b) in part.items()]}
        self.models = {n: load(m) for n, (m, _) in part.items()}
        self.parts = {n: type("Server", (), {"lock": threading.Lock()})() for n in part}
        self.engine, self.held = self, []

    def hold_bus(self, bus, on):
        self.held.append((bus, on))


def test_a_stuck_part_holds_the_bus_until_the_fault_ends():
    b = Board()
    for mode in ("stuck", "stuck", "none", "noisy", "stuck", "unplugged"):
        fail(b, "rh", mode)
    assert b.held == [("i2c1", n) for n in (1, 1, 0, 1, 0)]
    fail(b, "rh", "stretching")
    assert b.held[-1] == ("i2c1", 2)
    with pytest.raises(ValueError, match="only an I2C part"):
        fail(b, "tc", "stuck")


def test_a_part_that_stops_inside_a_transfer(tmp_path):
    b = Board()
    b.board["parts"][0]["address"] = 0x44
    b.hold_bus = lambda bus, line, within=(): b.held.append((bus, line, within))
    fail(b, "rh", {"mode": "stretching", "after_bytes": 2, "for": "3ms"})
    fail(b, "rh", "none")
    assert b.held == [("i2c1", 2, (0x44, 2, 3000)), ("i2c1", 0, ())]
    for wires, ok in (({"bus": "i2c0"}, True), ({"bus": "i2c", "pins": {"sda": "GPIO6", "scl": "GPIO7"}}, False)):
        sc = {"board": {"name": "x", "engine": "qemu", "machine": "esp32c3", "parts": [{"name": "rh", "model": "sht4x", **wires, "address": 0x44}]},
              "firmware": "x.elf", "steps": [{"fault": {"rh": {"mode": "stretching", "after_bytes": 2}}}]}
        (tmp_path / "s.yaml").write_text(yaml.safe_dump(sc))
        assert ("after_bytes is for" not in "\n".join(map(str, check(tmp_path / "s.yaml")[2]))) == ok


def test_a_part_on_a_bus_by_hand_holds_either_line():
    b = Board()
    b.hold_wires = lambda pins, line: b.held.append((pins["sda"], line))
    entry = next(p for p in b.board["parts"] if p["name"] == "rh")
    entry.update(bus="i2c", pins={"sda": "GPIO6", "scl": "GPIO7"})
    for mode in ("stuck", "stretching", "none", "noisy", "stretching", "unplugged", "none"):
        fail(b, "rh", mode)
    assert b.held == [("GPIO6", n) for n in (1, 2, 0, 2, 0)]
    assert holds(entry, "renode") == holds(entry, "qemu") == ("stuck", "stretching") and holds(entry, "esp-emu") == ()
    assert holds({"bus": "i2c1"}, "renode") == holds({"bus": "i2c1"}, "qemu") == ("stuck", "stretching") and holds({"bus": "spi1"}, "renode") == holds({"bus": "i2c0"}, "esp-emu") == ()


@pytest.mark.parametrize("board, known", [({"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1"}, True), ({"engine": "renode", "platform": "simora:stm32h743.repl", "uart": "usart3"}, True),
                                          ({"engine": "renode", "platform": "platforms/cpus/nrf52840.repl", "uart": "uart0"}, True), ({"engine": "qemu", "machine": "esp32c3"}, True), ({"engine": "esp-emu", "machine": "esp32c6"}, False)])
def test_the_checker_knows_where_a_part_can_hold_the_bus(tmp_path, board, known):
    sc = {"board": {"name": "x", **board, "parts": [{"name": "rh", "model": "sht4x", "bus": "i2c1", "address": 0x44},
                                                    {"name": "tc", "model": "max31855", "bus": "spi1", "cs": "PA4"}]},
          "firmware": "x.elf", "steps": [{"fault": {"rh": "stuck"}}, {"fault": {"tc": "stuck"}}]}
    (tmp_path / "s.yaml").write_text(yaml.safe_dump(sc))
    problems = "\n".join(map(str, check(tmp_path / "s.yaml")[2]))
    assert ("steps[0].fault.rh: stuck" not in problems) == known and "steps[1].fault.tc: stuck" in problems
    sc["steps"] = [{"fault": {"rh": "stretching"}}]
    for by_hand in (False, True):
        if by_hand:
            a, b = {"renode": ("PB4", "PB5"), "qemu": ("GPIO6", "GPIO7"), "esp-emu": ("GPIO6", "GPIO7")}[board["engine"]] if "nrf" not in board.get("platform", "") else ("P0.03", "P0.04")
            sc["board"]["parts"][0].update(bus="i2c", pins={"sda": a, "scl": b})
        (tmp_path / "s.yaml").write_text(yaml.safe_dump(sc))
        assert ("fault.rh: stretching is for" not in "\n".join(map(str, check(tmp_path / "s.yaml")[2]))) == known
