# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SHT3x and AHT20 models: command protocol, CRC, scaling, byte-wise reads."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def crc8(data):
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc << 1 ^ 0x31) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
    return crc


def test_sht3x_single_shot_and_status():
    s = model.load("sht3x")
    s.strict = False   # timing: test_strict_timing_of_the_older_models
    s.set_input("temperature_c", 23.5)
    s.set_input("humidity_pct", 45)
    s.i2c_write(bytes([0x24, 0x00]))
    r = s.i2c_read(1) + s.i2c_read(5)                    # byte-wise, as QEMU's bus asks
    assert abs(-45 + 175 * (r[0] << 8 | r[1]) / 65535 - 23.5) < 0.01
    assert abs(100 * (r[3] << 8 | r[4]) / 65535 - 45) < 0.01
    assert r[2] == crc8(r[:2]) and r[5] == crc8(r[3:5])
    assert crc8(bytes([0xBE, 0xEF])) == 0x92             # datasheet 4.12 example
    s.i2c_write(bytes([0xF3, 0x2D]))
    assert s.i2c_read(3)[:2] == bytes([0x80, 0x10])


def test_aht20_init_trigger_and_frame():
    a = model.load("aht20")
    a.strict = False
    assert a.i2c_read(1)[0] & 0x08 == 0                  # not calibrated at power-up
    a.i2c_write(bytes([0xBE, 0x08, 0x00]))
    assert a.i2c_read(1)[0] & 0x08
    a.set_input("temperature_c", 23.5)
    a.set_input("humidity_pct", 45)
    a.i2c_write(bytes([0xAC, 0x33, 0x00]))
    b = a.i2c_read(3) + a.i2c_read(4)
    assert b[6] == crc8(b[:6])
    h = b[1] << 12 | b[2] << 4 | b[3] >> 4
    t = (b[3] & 15) << 16 | b[4] << 8 | b[5]
    assert abs(h / 1048576 * 100 - 45) < 0.01 and abs(t / 1048576 * 200 - 50 - 23.5) < 0.01
    assert a.i2c_read(1)[0] == 0x08                      # frame done: status again
