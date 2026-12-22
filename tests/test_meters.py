# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""ADS1115 and INA219 models: register protocol, scaling, byte-wise reads."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def read16(dev, ptr, bytewise=False):
    dev.i2c_write(bytes([ptr]))
    raw = dev.i2c_read(1) + dev.i2c_read(1) if bytewise else dev.i2c_read(2)
    return int.from_bytes(raw, "big")


def test_ads1115_single_shot_and_scaling():
    a = model.load("ads1115")
    a.strict = False
    a.set_input("ain0_mv", 1650)
    a.set_input("ain3_mv", 100)
    assert read16(a, 1) == 0x8583                       # reset value
    a.i2c_write(bytes([1, 0xC3, 0x83]))                 # start, AIN0 vs GND, 4.096 V, single shot
    assert read16(a, 1) & 0x8000 == 0                   # still converting at the first look
    assert read16(a, 1) & 0x8000                        # done
    assert read16(a, 0) == 13200                        # 1650 / 4096 * 32768
    a.i2c_write(bytes([1, 0x83, 0x83]))                 # AIN0 - AIN1 (both 0 mV or 1650), 4.096 V, single shot: continuous or not, a byte-wise read matches
    assert read16(a, 0, bytewise=True) == read16(a, 0)


def test_ads1115_negative_and_clipping():
    a = model.load("ads1115")
    a.strict = False
    a.set_input("ain0_mv", 0)
    a.set_input("ain1_mv", 1000)
    a.i2c_write(bytes([1, 0x81, 0x83]))                 # start, mux 0 (AIN0 - AIN1), 6.144 V
    read16(a, 1)
    raw = read16(a, 0)
    assert raw >= 0x8000 and raw - 0x10000 == round(-1000 / 6144 * 32768)
    a.set_input("ain0_mv", 5000)
    a.set_input("ain1_mv", 0)
    a.i2c_write(bytes([1, 0xC5, 0x83]))                 # start, AIN0 vs GND, 2.048 V, single shot
    read16(a, 1)
    assert read16(a, 0) == 0x7FFF                       # clipped


def test_ina219_registers():
    p = model.load("ina219")
    p.strict = False
    p.set_input("bus_v", 12.0)
    p.set_input("shunt_mv", 25.0)
    assert read16(p, 0) == 0x399F
    assert read16(p, 1) == 2500
    assert read16(p, 2) >> 3 == 3000 and read16(p, 2) & 2   # 4 mV steps, conversion ready
    assert read16(p, 4) == 0                            # no calibration yet
    p.i2c_write(bytes([5, 0x10, 0x00]))                 # calibration 4096: current register = shunt register
    assert read16(p, 4) == 2500
    assert read16(p, 3) == 2500 * 3000 // 5000
    p.set_input("shunt_mv", -10.0)
    assert read16(p, 1, bytewise=True) == (-1000) & 0xFFFF


def test_ina219_shunt_clips_at_the_pga_range():
    p = model.load("ina219")
    p.strict = False
    p.set_input("shunt_mv", 300.0)
    p.i2c_write(bytes([0, 0x01, 0x9F]))                 # PGA /1: +-40 mV
    assert read16(p, 1) == 4000
