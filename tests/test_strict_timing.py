# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Strict timing of the older I2C models (S3-04c): a read before the datasheet's measurement time gets the
previous result or a busy flag; the same read after the time gets the new one."""
from simora import model


def test_sht4x_too_early_gets_the_previous_result():
    s = model.load("sht4x")
    s.set_input("temperature_c", 30)
    s.i2c_write(bytes([0xFD]))                       # high precision: 8.3 ms
    s.now = 0.005
    assert s.i2c_read(6)[:2] == b"\x00\x00"          # zeros before the first result (T = -45 C)
    s.i2c_write(bytes([0xFD]))
    s.now = 0.005 + 0.0083
    assert s.i2c_read(6)[:2] != b"\x00\x00"


def test_sht3x_without_stretching_waits_with_stretching_not():
    s = model.load("sht3x")
    s.set_input("temperature_c", 30)
    s.i2c_write(bytes([0x24, 0x00]))                 # high repeatability, no stretching: 15.5 ms
    s.now = 0.010
    early = s.i2c_read(6)
    s.now = 0.016
    assert s.i2c_read(6) != early
    s.i2c_write(bytes([0x2C, 0x06]))                 # clock stretching: the part holds the bus
    assert s.i2c_read(6) != early


def test_sht3x_periodic_gives_each_result_once():
    s = model.load("sht3x")
    s.set_input("temperature_c", 23.5)
    s.set_input("humidity_pct", 40)
    fetch = bytes([0xE0, 0x00])
    s.i2c_write(bytes([0x22, 0x20]))                 # twice a second, medium repeatability: 6.5 ms
    idle = s.ua("idle_periodic")
    assert idle < s.draws()[0][1] < idle + 800 * 0.01
    s.now = 0.005
    s.i2c_write(fetch)
    assert s.i2c_read_nack()                         # the first one is not ready
    for at, there in ((0.007, True), (0.4, False), (0.507, True), (2.6, True), (2.7, False)):
        s.now = at
        s.i2c_write(fetch)
        assert s.i2c_read_nack() is not there
        if there:
            raw = s.i2c_read(6)
            assert abs(-45 + 175 * (raw[0] << 8 | raw[1]) / 65535 - 23.5) < 0.01 and abs(100 * (raw[3] << 8 | raw[4]) / 65535 - 40) < 0.01
    s.i2c_write(bytes([0x30, 0x93]))                 # stop: single shots again
    s.i2c_write(fetch)
    assert s.i2c_read_nack()
    s.i2c_write(bytes([0x2C, 0x06]))
    assert not s.i2c_read_nack() and s.i2c_read(6)[:2] == raw[:2]


def test_aht20_busy_for_80_ms():
    a = model.load("aht20")
    a.i2c_write(bytes([0xBE, 0x08, 0x00]))
    a.i2c_write(bytes([0xAC, 0x33, 0x00]))
    a.now = 0.050
    assert a.i2c_read(7)[0] & 0x80                   # busy
    a.now = 0.081
    assert not a.i2c_read(7)[0] & 0x80


def test_bh1750_first_result_after_the_measurement_time():
    b = model.load("bh1750")
    b.set_input("lux", 300)
    b.i2c_write(bytes([0x01]))
    b.i2c_write(bytes([0x20]))                       # one-time, high resolution: 180 ms
    b.now = 0.100
    assert b.i2c_read(2) == b"\x00\x00"
    b.now = 0.181
    assert b.i2c_read(2) != b"\x00\x00"


def test_ads1115_os_bit_and_result_after_one_over_dr():
    a = model.load("ads1115")
    a.set_input("ain0_mv", 1000)
    a.i2c_write(bytes([0x01, 0xC3, 0x03]))           # AIN0, 4.096 V, single shot, 8 SPS: 125 ms
    a.now = 0.060
    a.i2c_write(bytes([0x01]))
    assert not a.i2c_read(2)[0] & 0x80                # still converting, however often it is polled
    assert not a.i2c_read(2)[0] & 0x80
    a.i2c_write(bytes([0x00]))
    assert a.i2c_read(2) == b"\x00\x00"              # previous result
    a.now = 0.126
    a.i2c_write(bytes([0x01]))
    assert a.i2c_read(2)[0] & 0x80
    a.i2c_write(bytes([0x00]))
    assert int.from_bytes(a.i2c_read(2), "big") == round(1000 / 4096 * 32768)


def test_ina219_and_ina226_read_zero_until_the_first_conversion():
    for name, cfg, t in (("ina219", 0x0007, 0.000168),   # 9-bit bus and shunt: 84 + 84 us
                         ("ina226", 0x4127, 0.0022)):     # 1 average, 1.1 ms + 1.1 ms
        d = model.load(name)
        d.set_input("bus_v", 5.0)
        d.now = 0.001
        d.i2c_write(bytes([0x00, cfg >> 8, cfg & 0xFF]))   # configuration: conversions start again
        d.i2c_write(bytes([0x02]))
        d.now = 0.001 + t / 2
        assert d.i2c_read(2) == b"\x00\x00", name
        d.now = 0.001 + t
        assert d.i2c_read(2) != b"\x00\x00", name


def test_sht_models_nack_a_read_while_measuring():
    s = model.load("sht4x")
    assert not s.i2c_read_nack()
    s.i2c_write(bytes([0xFD]))
    assert s.i2c_read_nack()                          # QEMU's bridge NACKs the read address
    s.now = 0.0083
    assert not s.i2c_read_nack()
    s.strict = False
    s.i2c_write(bytes([0xFD]))
    assert not s.i2c_read_nack()                      # lenient: no measurement time
    t = model.load("sht3x")
    t.i2c_write(bytes([0x2C, 0x06]))                  # clock stretching: the part holds the bus instead
    assert not t.i2c_read_nack()
    t.i2c_write(bytes([0x24, 0x00]))
    assert t.i2c_read_nack()
