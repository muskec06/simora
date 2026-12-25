# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX31865 and ADS1220 models against their data sheets' own tables and examples."""
import math

import pytest

from simora import model


def xfer(m, *tx):
    m.spi_select()
    out = [m.spi_exchange(b) for b in tx]
    m.spi_deselect()
    return out


# --- MAX31865 (Maxim 19-6478) ---
def rtd(strict=True, **inputs):
    m = model.load("max31865")
    m.strict = strict
    for k, v in inputs.items():
        m.set_input(k, v)
    return m


def data(m):
    r = xfer(m, 0x01, 0, 0)
    return r[1] << 8 | r[2]


def one_shot(m):
    m.now += 1.0
    xfer(m, 0x80, 0x80)
    m.now += 0.0115                     # bias start-up 10 ms and 1 ms
    xfer(m, 0x80, 0xA0)
    m.now += 0.055
    return data(m)


@pytest.mark.parametrize("t, reg", [(-200, 0x0BDA), (-175, 0x12B4), (-150, 0x196C), (525, 0xB922), (550, 0xBE64)])
def test_max31865_table_9(t, reg):
    assert one_shot(rtd(temperature_c=t, rref_ohm=400)) == pytest.approx(reg, abs=2)   # one digit: the table's resistances are rounded


def test_max31865_registers_and_addresses():
    m = rtd()
    assert xfer(m, 0x00, *[0] * 9)[1:] == [0, 0, 0, 0xFF, 0xFF, 0, 0, 0, 0xFF]       # table 1; invalid addresses read FFh
    xfer(m, 0x83, 0x12, 0x34, 0x56, 0x78, 0x99)                                    # 07h is read-only
    assert xfer(m, 0x03, 0, 0, 0, 0, 0)[1:] == [0x12, 0x34, 0x56, 0x78, 0]
    assert xfer(m, 0x7F, 0, 0)[1:] == [0xFF, 0x00]                                # wraps to 00h


def test_max31865_conversion_times_and_drdy():
    m = rtd(temperature_c=0)
    xfer(m, 0x80, 0x81)                 # bias, 50 Hz notch
    m.now = 0.02
    xfer(m, 0x80, 0xA1)
    assert xfer(m, 0x00, 0)[1] == 0x81   # the one-shot bit clears itself
    m.now = 0.02 + 0.0655
    assert data(m) == 0 and m.lines["drdy"] == 1
    m.now = 0.02 + 0.0661
    m.tick()
    assert m.lines["drdy"] == 0
    assert data(m) >> 1 == round(100 / 430 * 32768) and m.lines["drdy"] == 1
    xfer(m, 0x80, 0xC0)                 # automatic, 60 Hz: 55 ms, then every 17.6 ms
    t = m.now
    done = []
    for k in range(1, 1200):
        m.now = t + k / 1e4
        m.tick()
        if m.lines["drdy"] == 0:
            done.append(k / 10)
            data(m)
    assert done == pytest.approx([55, 72.6, 90.2, 107.8], abs=0.11)


def test_max31865_needs_its_bias():
    m = rtd(temperature_c=100)
    xfer(m, 0x80, 0x20)                 # one shot without bias
    m.now = 0.1
    assert data(m) >> 1 == 0
    right = round(138.5055 / 430 * 32768)
    xfer(m, 0x80, 0xA0)                 # at once with it: the voltage still rises
    m.now = 0.2
    assert data(m) >> 1 < right / 2
    assert one_shot(m) >> 1 == pytest.approx(right, abs=1)


def test_max31865_faults_latch():
    m = rtd(open=1)
    d = one_shot(m)
    assert d == 0xFFFF and xfer(m, 0x07, 0)[1] == 0x80        # full scale, above the threshold FFFFh
    m.set_input("open", 0)
    assert one_shot(m) & 1                                    # latched
    xfer(m, 0x80, 0x82)
    assert xfer(m, 0x00, 0)[1] == 0x80 and xfer(m, 0x07, 0)[1] == 0 and one_shot(m) & 1 == 0
    m.set_input("short", 1)
    assert one_shot(m) == 1 and xfer(m, 0x07, 0)[1] == 0x40
    m.set_input("short", 0)
    xfer(m, 0x80, 0x82)
    before = one_shot(m)
    m.set_input("overvoltage", 1)
    m.set_input("temperature_c", 300)
    assert one_shot(m) == before | 1 and xfer(m, 0x07, 0)[1] == 0x04


def test_max31865_fault_cycle():
    m = rtd(lead_short=1)
    assert one_shot(m) & 1 == 0          # the data look right
    xfer(m, 0x80, 0x84)
    assert xfer(m, 0x00, 0)[1] == 0x84   # still running
    m.now += 0.0007
    assert xfer(m, 0x00, 0)[1] == 0x80 and xfer(m, 0x07, 0)[1] == 0x18
    xfer(m, 0x80, 0x82)
    xfer(m, 0x80, 0xA4)                  # one shot and cycle together: both ignored
    m.now += 0.1
    assert xfer(m, 0x07, 0)[1] == 0
    xfer(m, 0x80, 0x88)                  # by hand
    m.now += 0.001
    assert xfer(m, 0x00, 0)[1] == 0x88
    xfer(m, 0x80, 0x8C)
    assert xfer(m, 0x00, 0)[1] == 0x80 and xfer(m, 0x07, 0)[1] == 0x18


def test_max31865_lenient_follows_the_input():
    m = rtd(strict=False, temperature_c=0)
    xfer(m, 0x80, 0xC0)
    assert data(m) >> 1 == round(100 / 430 * 32768)
    m.set_input("temperature_c", 100)
    assert data(m) >> 1 == round(138.5055 / 430 * 32768)


# --- ADS1220 (TI SBAS501D) ---
def adc(strict=True, **inputs):
    m = model.load("ads1220")
    m.strict = strict
    for k, v in inputs.items():
        m.set_input(k, v)
    return m


def signed(b):
    v = b[0] << 16 | b[1] << 8 | b[2]
    return v - (1 << 24) if v & 0x800000 else v


def convert(m, r0, r1=0, r2=0, r3=0, wait=0.06):
    xfer(m, 0x43, r0, r1, r2, r3)
    m.now += wait
    return signed(xfer(m, 0x10, 0, 0, 0)[1:])


def test_ads1220_codes_of_table_8_6():
    fs = 2048.0
    lsb = fs / (1 << 23)
    for mv, code in ((fs, 0x7FFFFF), (fs - lsb, 0x7FFFFF), (lsb, 1), (0, 0)):
        assert convert(adc(ain0_mv=mv), 0x00) == code
    assert convert(adc(ain1_mv=lsb), 0x00) == -1
    assert convert(adc(ain1_mv=fs), 0x00) == -(1 << 23)


def test_ads1220_mux_gain_reference():
    m = adc(ain0_mv=1000, ain1_mv=990, ain2_mv=500, ain3_mv=100, ref0_mv=2500, avdd_mv=3300)
    assert convert(m, 0x0E) == round(10 * 128 / 2048 * 2 ** 23)               # AIN0-AIN1, gain 128
    assert convert(m, 0x60) == round(-10 / 2048 * 2 ** 23)                   # AIN1-AIN0
    assert convert(m, 0xA1, r2=0x40) == round(500 / 2500 * 2 ** 23)          # AIN2-AVSS, REFP0
    assert convert(m, 0xA1, r2=0xC0) == round(500 / 3300 * 2 ** 23)          # supply as reference
    assert convert(m, 0x80) == 0                                            # AIN0-AVSS with the PGA on
    assert convert(m, 0xD1) == round(3300 / 4 / 2048 * 2 ** 23)              # supply monitor


def test_ads1220_temperature_examples():
    for t, code in ((75, 0x0960), (-25, 0x3CE0)):                          # 8.3.13.1
        assert (convert(adc(internal_c=t), 0, r1=0x02) & 0xFFFFFF) >> 10 == code


def test_ads1220_conversion_time_and_commands():
    m = adc(ain0_mv=100)
    m.now = 1.0
    m.tick()
    assert m.lines["drdy"] == 0                                            # the conversion after power-up
    xfer(m, 0x41, 0x00, 0xC0)                                              # 1000 SPS: starts one conversion
    assert m.lines["drdy"] == 1
    done = 4242 / 4.096e6 / 0.98 + 50e-6
    m.now += done - 1e-6
    assert signed(xfer(m, 0x10, 0, 0, 0)[1:]) == 0                         # still the old result
    m.set_input("ain0_mv", 200)
    m.now += 2e-6
    assert signed(xfer(m, 0, 0, 0)) == round(100 / 2048 * 2 ** 23)           # without RDATA; the input when it began
    assert xfer(m, 0x23, 0, 0, 0, 0)[1:] == [0x00, 0xC0, 0, 0]
    xfer(m, 0x06)
    assert xfer(m, 0x23, 0, 0, 0, 0)[1:] == [0, 0, 0, 0]


def test_ads1220_continuous():
    m = adc(ain0_mv=100)
    xfer(m, 0x41, 0x00, 0xC4)
    m.now += 0.01
    m.tick()
    xfer(m, 0x10, 0, 0, 0)
    m.now += 0.01
    m.tick()
    assert m.lines["drdy"] == 1                                            # set up, but not started
    xfer(m, 0x08)
    t, n = m.now, 0
    for k in range(1, 10001):
        m.now = t + k / 1e5
        m.tick()
        if m.lines["drdy"] == 0:
            n += 1
            assert signed(xfer(m, 0x10, 0, 0, 0)[1:]) == round(100 / 2048 * 2 ** 23)
    assert n == math.floor(0.1 / (4144 / 4.096e6 / 0.98))


def test_a_result_is_never_older_than_its_conversion():
    """Read once a second, automatic conversions show the input of a moment ago, not of the last read."""
    m = rtd(temperature_c=0)
    xfer(m, 0x80, 0x80)
    m.now = 0.02
    xfer(m, 0x80, 0xC0)
    m.now = 1.0
    data(m)
    m.now = 1.5
    m.set_input("temperature_c", 100)
    m.now = 2.0
    assert data(m) >> 1 == round(138.5055 / 430 * 32768)
    a = adc(ain0_mv=100)
    xfer(a, 0x41, 0x00, 0xC4)
    xfer(a, 0x08)
    a.now = 1.0
    xfer(a, 0x10, 0, 0, 0)
    a.now = 1.5
    a.set_input("ain0_mv", 200)
    a.now = 2.0
    assert signed(xfer(a, 0x10, 0, 0, 0)[1:]) == round(200 / 2048 * 2 ** 23)
