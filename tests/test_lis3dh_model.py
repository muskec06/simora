# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""LIS3DH model: scaling per range and mode, data-ready flag and line, auto-increment bit, read-ahead safety."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def dev(ctrl1=0x57, ctrl4=0x88, ctrl3=0x10):
    m = model.load("lis3dh")
    for reg, v in ((0x20, ctrl1), (0x23, ctrl4), (0x22, ctrl3)):
        m.i2c_write(bytes([reg, v]))
    return m


def axes(m, start=0x28):
    m.i2c_write(bytes([start | 0x80]))
    d = m.i2c_read(6)
    return [int.from_bytes(d[i:i + 2], "little", signed=True) for i in (0, 2, 4)]


def test_scaling_high_resolution_by_range():
    for fs, sens in ((0, 1), (1, 2), (2, 4), (3, 12)):
        m = dev(ctrl4=0x88 | fs << 4)
        m.set_input("x_mg", 960)
        m.set_input("y_mg", -480)
        assert [v / 16 * sens for v in axes(m)][:2] == [960, -480]


def test_normal_and_low_power_modes_and_clipping():
    m = dev(ctrl1=0x57, ctrl4=0x80)            # 10 bit, 2 g: 4 mg per digit, left-justified (x64)
    m.set_input("x_mg", 400)
    assert axes(m)[0] == 100 << 6
    m = dev(ctrl1=0x5F, ctrl4=0x80)            # low power, 8 bit, 2 g: 16 mg per digit (x256)
    m.set_input("x_mg", 800)
    assert axes(m)[0] == 50 << 8
    m = dev(ctrl4=0x88)                        # 2 g full scale clips at 12 bit
    m.set_input("z_mg", 9000)
    assert axes(m)[2] == 2047 << 4


def test_data_ready_flag_and_line():
    m = dev()
    m.set_input("z_mg", 1000)
    assert dict(m.line_changes())["int1"] == 1
    m.i2c_write(bytes([0x27]))
    assert m.i2c_read(1) == b"\x08"
    axes(m)                                    # reading through OUT_Z_H consumes the sample
    assert dict(m.line_changes())["int1"] == 0
    m.tick()
    assert dict(m.line_changes())["int1"] == 1
    m.i2c_write(bytes([0x22, 0x00]))           # I1_ZYXDA off: the line stays low, the flag still sets
    assert dict(m.line_changes())["int1"] == 0


def test_status_read_ahead_does_not_consume_the_sample():
    m = dev()
    m.set_input("z_mg", 500)
    m.i2c_write(bytes([0x27]))
    m.i2c_read(32)                             # Renode's bridge reads ahead from the status register
    m.i2c_write(bytes([0x27]))
    assert m.i2c_read(1) == b"\x08"


def test_power_down_and_disabled_axis():
    m = dev(ctrl1=0x07)                        # ODR 0: power-down
    m.set_input("x_mg", 100)
    m.i2c_write(bytes([0x27]))
    assert m.i2c_read(1) == b"\x00"
    m = dev(ctrl1=0x56)                        # X axis disabled
    m.set_input("x_mg", 100)
    m.set_input("y_mg", 100)
    assert axes(m)[:2] == [0, 100 * 16]


def test_spi_protocol():
    m = dev()
    m.set_input("y_mg", 64)
    m.spi_select()
    m.spi_exchange(0x80 | 0x40 | 0x28)
    raw = bytes(m.spi_exchange(0) for _ in range(6))
    assert int.from_bytes(raw[2:4], "little") == 64 * 16
    m.spi_select()
    m.spi_exchange(0x80 | 0x0F)
    assert m.spi_exchange(0) == 0x33
