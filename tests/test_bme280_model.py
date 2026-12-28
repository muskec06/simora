# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""models/bme280.py on the host: the reference values of Verino's native driver test, the inverse
compensation, and the I2C register behaviour the Renode spike relies on."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402


def new(**attrs):
    m = model.load("bme280")
    m.strict = False   # register math only; the conversion timing has its own test
    for k, v in attrs.items():
        setattr(m, k, v)
    m.reset()
    return m


def test_reference_values_match_verino_native_test():
    t, p, h = new().expected()
    assert t == pytest.approx(25.0825, abs=1e-4)
    assert p == pytest.approx(100653.267, abs=1e-3)
    assert h == pytest.approx(55.0007, abs=1e-4)


def test_reference_registers_match_verino_replay_script():
    m = new()
    m.i2c_write(bytes([0x88]))
    assert m.i2c_read(26).hex(" ").upper() == \
        "70 6B 43 67 18 FC 7D 8E 43 D6 D0 0B 27 0B 8C 00 F9 FF 8C 3C F8 C6 70 17 00 4B"
    m.i2c_write(bytes([0xF7]))
    assert m.i2c_read(8).hex(" ").upper() == "65 5A C0 7E ED 00 75 30"


@pytest.mark.parametrize("name,value,index,tol", [
    ("temperature_c", 31.5, 0, 0.01), ("temperature_c", -10.0, 0, 0.01),
    ("pressure_pa", 95000.0, 1, 0.5), ("humidity_pct", 80.0, 2, 0.01)])
def test_inputs_round_trip_and_hold_the_others(name, value, index, tol):
    m = new()
    before = m.expected()
    m.set_input(name, value)
    after = m.expected()
    assert after[index] == pytest.approx(value, abs=tol)
    for i in range(3):
        if i != index:   # the others stay at their values to within one ADC step
            assert after[i] == pytest.approx(before[i], abs=[0.01, 2.0, 0.02][i])


def test_unknown_input_is_refused():
    with pytest.raises(KeyError):
        new().set_input("altitude_m", 100)
    with pytest.raises(ValueError):          # outside the operating range in bme280.yaml
        new().set_input("temperature_c", 120)


def test_register_pointer_and_writes():
    m = new()
    m.i2c_write(bytes([0xF4, 0x27, 0xA0]))   # F4 then F5, auto-increment
    assert m.regs[0xF4] == 0x27 and m.regs[0xF5] == 0xA0
    m.i2c_write(bytes([0xD0, 0x55]))         # chip id is read-only
    m.i2c_write(bytes([0xD0]))
    assert m.i2c_read(1) == bytes([0x60])


def test_forced_mode_returns_to_sleep_and_soft_reset():
    m = new()
    m.i2c_write(bytes([0xF4, 0x25]))
    assert m.regs[0xF4] & 0x03 == 0          # one conversion, then sleep
    m.set_input("temperature_c", 40.0)
    m.i2c_write(bytes([0xE0, 0xB6]))         # soft reset: the registers' defaults, not another weather (Adafruit's library begins with one)
    assert m.regs[0xF4] == 0 and m.expected()[0] == pytest.approx(40.0, abs=1e-2)
    assert new().expected()[0] == pytest.approx(25.0825, abs=1e-4)   # nothing set: the reference state


def test_negative_twin_wrong_chip_id():
    m = new(chip_id=0x58)
    m.i2c_write(bytes([0xD0]))
    assert m.i2c_read(1) == bytes([0x58])


def test_strict_timing_reset_values_and_conversion_time():
    m = model.load("bme280")
    rd = lambda a, n: (m.i2c_write(bytes([a])), m.i2c_read(n))[1]
    assert rd(0xF7, 8) == bytes([0x80, 0, 0, 0x80, 0, 0, 0x80, 0])     # before the first conversion
    m.now = 1.0
    m.i2c_write(bytes([0xF2, 0x01]))
    m.i2c_write(bytes([0xF4, 0x25]))                                   # forced, T x1, P x1, H x1
    t_ms = 1.25 + 2.3 + 2.875 + 2.875                                  # t_measure,max (section 9.1)
    assert abs(m.t_measure_s(0x25) * 1000 - t_ms) < 1e-9
    m.now = 1.0 + t_ms / 1000 - 1e-6
    assert rd(0xF3, 1) == b"\x08" and rd(0xF7, 2) == b"\x80\x00"     # still measuring
    m.now = 1.0 + t_ms / 1000
    assert rd(0xF3, 1) == b"\x00" and rd(0xF7, 2) != b"\x80\x00"
    m.set_input("temperature_c", 40)
    before = rd(0xFA, 3)
    assert rd(0xFA, 3) == before                                        # forced: held until the next conversion
