# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MCP23017 and DS3231 models: pin read-back, byte-wise reads, a clock that follows virtual time."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def test_mcp23017_pins_and_latch():
    m = model.load("mcp23017")
    m.i2c_write(bytes([0x00, 0xFE, 0xFF]))              # GPA0 output
    m.i2c_write(bytes([0x14, 0x01, 0x00]))              # latch A0 high
    m.i2c_write(bytes([0x12]))
    assert m.i2c_read(2) == bytes([0xFF, 0xFF])
    m.set_input("gpb", 0xFE)
    m.i2c_write(bytes([0x12]))
    assert m.i2c_read(1) + m.i2c_read(1) == bytes([0xFF, 0xFE])   # byte-wise: GPA then GPB
    m.i2c_write(bytes([0x02, 0x00, 0x01]))              # IPOL inverts GPB0
    m.i2c_write(bytes([0x12]))
    assert m.i2c_read(2) == bytes([0xFF, 0xFF])


def test_ds3231_follows_virtual_time():
    d = model.load("ds3231")
    d.now = 0.0
    d.i2c_write(bytes([0x0F]))
    assert d.i2c_read(1)[0] & 0x80                      # OSF set at power-up
    d.i2c_write(bytes([0x00, 0x58, 0x59, 0x23, 0x04, 0x31, 0x12, 0x25]))   # 2025-12-31 23:59:58, weekday 4
    d.now = 3.0
    d.i2c_write(bytes([0x00]))
    assert d.i2c_read(7).hex() == "01000005010126"      # 2026-01-01 00:00:01, weekday advanced to 5


def test_ds3231_temperature_quarter_degrees():
    d = model.load("ds3231")
    d.set_input("temperature_c", 23.75)
    d.i2c_write(bytes([0x11]))
    assert d.i2c_read(2) == bytes([23, 0xC0])
