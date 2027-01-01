# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""board.timing: warn (T-061): a part that is used before it is ready goes on and tells it; a driver that looks first hears nothing."""
import pytest

from simora import model
from simora.runexpect import Expectations
from simora.runner import run_proof


def part(name, warn=True, **inputs):
    m = model.load(name)
    m.warn, m.now = warn, 1.0
    for k, v in inputs.items():
        m.set_input(k, v)
    return m


def told(m):
    return [text for text, _ in m.told.values()]


def xfer(m, *out):
    m.spi_select()
    got = [m.spi_exchange(b) for b in out]
    m.spi_deselect()
    return got


@pytest.mark.parametrize("name, measure, takes", [("sht4x", b"\xfd", 0.0083), ("sht3x", b"\x24\x00", 0.0155)])
def test_an_early_read_works_and_is_told_once(name, measure, takes):
    m, real = part(name, temperature_c=30.0), part(name, warn=False, temperature_c=30.0)
    for p in (m, real):
        p.i2c_write(measure)
        p.now += takes / 2
    assert real.i2c_read_nack() and not real.told
    assert not m.i2c_read_nack()
    early = m.i2c_read(6)
    m.i2c_read_nack()
    assert len(told(m)) == 1 and told(m)[0].startswith("was read ") and "too early: a real part does not answer" in told(m)[0]
    real.now += takes
    assert not real.i2c_read_nack() and real.i2c_read(6) == early   # what the part itself gives a little later


def test_a_driver_that_waits_hears_nothing():
    m = part("sht4x")
    m.i2c_write(b"\xfd")
    m.now += 0.0083
    assert not m.i2c_read_nack() and m.i2c_read(6) and not m.told


def test_a_busy_bit_stays_true():
    m = part("aht20", temperature_c=30.0)
    m.i2c_write(b"\xbe\x08\x00")
    m.i2c_write(b"\xac\x33\x00")
    assert m.i2c_read(1)[0] & 0x80 and not m.told           # polling the status byte
    assert not m.i2c_read(7)[0] & 0x80 and len(m.told) == 1   # reading the result all the same
    f = part("w25q32")
    xfer(f, 0x06)
    xfer(f, 0x20, 0, 0, 0)
    assert xfer(f, 0x05, 0)[1] & 1 and not f.told
    xfer(f, 0x06)
    assert f.wel and "06h" in told(f)[0]


def test_an_eeprom_is_polled_and_a_lost_transfer_is_told():
    m = part("eeprom_24lc256")
    m.i2c_write(b"\x00\x00A")
    while m.i2c_write_nack():   # acknowledge polling
        m.now += 0.0005
    m.i2c_write(b"\x00\x40B")
    m.now += 1.0
    assert not m.i2c_write_nack() and m.mem[0x40] == 0x42 and not m.told
    m.i2c_write(b"\x00\x80C")
    assert m.i2c_write_nack()   # the next page at once, and nobody asks again
    m.now += 0.5
    assert not m.i2c_write_nack() and "5.0 ms too early" in told(m)[0] and "is lost" in told(m)[0]


@pytest.mark.parametrize("name, writes, value, want", [
    ("bh1750", [b"\x10"], {"lux": 100.0}, 2),
    ("scd4x", [b"\x21\xb1", b"\xec\x05"], {"co2_ppm": 800.0}, 9),
    ("ina219", [b"\x00\x39\x9f", b"\x02"], {"bus_v": 5.0}, 2),
    ("ina226", [b"\x00\x41\x27", b"\x02"], {"bus_v": 5.0}, 2),
    ("ads1115", [b"\x01\xc3\x83", b"\x00"], {"ain0_mv": 1000.0}, 2),
    ("bme280", [b"\xf4\x25", b"\xf7"], {"temperature_c": 30.0}, 8)])
def test_an_early_result_is_the_one_that_comes(name, writes, value, want):
    now, later = part(name, **value), part(name, **value)
    for m in (now, later):
        m.now = 10.0
        for w in writes:
            m.now += 0.0001
            if w == writes[-1] and len(writes) > 1 and m is later:
                m.now += 6.0
            m.i2c_write(w)
    if len(writes) == 1:
        later.now += 6.0
    assert now.i2c_read(want) == later.i2c_read(want)
    assert len(now.told) == 1 and not later.told


def test_the_run_says_it_and_proves_nothing():
    m = part("sht4x")
    m.i2c_write(b"\xfd")
    m.i2c_read_nack()

    class R(Expectations):
        models = {"rh": m}
    assert R().timing_notes()[0].startswith("rh was read 8.3 ms too early")
    p = run_proof({"rh": m})
    assert p["too_early"] == ["rh"] and not p["proven"]
    assert "too_early" not in run_proof({"rh": part("sht4x")})
