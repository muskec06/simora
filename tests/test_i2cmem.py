# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""24LC256 EEPROM and MB85RC256V FRAM models (DS20001203Y; DS501-00017-3v0-E)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402
from simora.i2cmux import Router  # noqa: E402


def read(m, at, n):
    m.i2c_write(bytes([at >> 8, at & 0xFF]))
    return m.i2c_read(n)


def after_cycle(m):
    m.now += 0.0051


def test_eeprom_page_write_wraps_in_its_page():
    m = model.load("eeprom_24lc256")
    m.i2c_write(bytes([0x00, 0x7E, 1, 2, 3, 4]))          # page 0040h..007Fh: two bytes fit, two wrap
    after_cycle(m)
    assert read(m, 0x7E, 4) == bytes([1, 2, 0xFF, 0xFF])
    assert read(m, 0x40, 3) == bytes([3, 4, 0xFF])


def test_eeprom_more_than_a_page_keeps_the_last_bytes():
    m = model.load("eeprom_24lc256")
    m.i2c_write(bytes([0, 0]) + bytes(range(66)))
    after_cycle(m)
    assert read(m, 0, 64) == bytes([64, 65]) + bytes(range(2, 64))


def test_eeprom_answers_nothing_during_the_write_cycle():
    m = model.load("eeprom_24lc256")
    m.now = 1.0
    m.i2c_write(bytes([0, 0]))                             # an address alone starts no cycle
    assert not m.i2c_write_nack()
    m.i2c_write(bytes([0, 0, 0x55]))
    m.now = 1.0049
    assert m.i2c_write_nack() and m.i2c_read_nack()
    m.i2c_write(bytes([0, 0, 0xAA]))                       # an engine that cannot refuse: the write is lost
    m.now = 1.0051
    assert not m.i2c_write_nack() and read(m, 0, 1) == b"\x55"


def test_eeprom_lenient_has_no_wait():
    m = model.load("eeprom_24lc256")
    m.strict = False
    m.i2c_write(bytes([0, 0, 0x55]))
    assert not m.i2c_write_nack() and read(m, 0, 1) == b"\x55"


def test_write_protect_drops_the_write_without_a_cycle():
    for name in ("eeprom_24lc256", "mb85rc256v"):
        m = model.load(name)
        before = read(m, 0, 1)
        m.set_input("wp", 1)
        m.i2c_write(bytes([0, 0, 0x55]))
        assert not m.i2c_write_nack() and read(m, 0, 1) == before


def test_content_stays_over_a_reset_and_the_address_rolls_over():
    for name in ("eeprom_24lc256", "mb85rc256v"):
        m = model.load(name)
        m.i2c_write(bytes([0x7F, 0xFF, 0x12]))
        after_cycle(m)
        m.i2c_write(bytes([0x80, 0x00, 0x34]))             # the top address bit is not decoded: 0000h
        after_cycle(m)
        m.reset()
        assert read(m, 0x7FFF, 2) == bytes([0x12, 0x34])


def test_fram_has_no_pages_and_no_wait():
    m = model.load("mb85rc256v")
    m.i2c_write(bytes([0, 0]) + bytes(range(100)))
    assert not m.i2c_write_nack() and read(m, 0, 100) == bytes(range(100))
    m.i2c_write(bytes([0x7F, 0xFF, 7, 8]))
    assert read(m, 0x7FFF, 2) == bytes([7, 8]) and read(m, 0, 1) == b"\x08"


def test_a_busy_eeprom_behind_a_multiplexer_refuses_too():
    class Mux:
        active = 1
    m = model.load("eeprom_24lc256")
    r = Router(0x50, [("mem", m, Mux(), 0)])
    r.i2c_write(bytes([0, 0, 1]))
    assert r.i2c_write_nack()
    r.now = 0.0051
    assert not r.i2c_write_nack()
