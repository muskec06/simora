# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MAX17048 model against its data sheet's register descriptions, and the busy times of the W25Q32."""
from simora import model

ALRT, RI, VH, VL, VR, HD, SC = 0x20, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20


def gauge(strict=True, **inputs):
    m = model.load("max17048")
    m.strict = strict
    for k, v in inputs.items():
        m.set_input(k, v)
    return m


def reg(m, a):
    m.i2c_write(bytes([a]))
    return int.from_bytes(m.i2c_read(2), "big")


def put(m, a, v):
    m.i2c_write(bytes([a, v >> 8, v & 0xFF]))


def at(m, t):
    m.now = t
    m.tick()


def test_values_and_first_update():
    m = gauge(cell_v=3.9, soc_pct=73.5, rate_pct_h=-20.8)
    assert [reg(m, a) for a in (8, 0x0A, 0x0C, 0x14, 0x18, 0x1A, 0xFE)] == [0x0011, 0x8030, 0x971C, 0x00FF, 0x9600, 0x0100, 0xFFFF]
    assert reg(m, 2) == 0
    at(m, 0.3)
    assert abs(reg(m, 2) * 78.125e-6 - 3.9) < 40e-6 and reg(m, 4) == 0
    assert reg(m, 0x16) == 0x10000 - 100
    at(m, 1.1)
    m.i2c_write(b"\x02")                       # one read over both: the address counts on
    assert m.i2c_read(4)[2:] == bytes([73, 128])


def test_single_byte_write_has_no_effect():
    m = gauge()
    m.i2c_write(bytes([0x0C, 0x55]))
    assert reg(m, 0x0C) == 0x971C


def test_low_soc_alert_is_a_falling_edge():
    m = gauge(soc_pct=20)
    put(m, 0x0C, 0x9700 | (32 - 15))
    at(m, 2)
    assert m.lines["alrt"] == 1
    m.set_input("soc_pct", 14.9)
    at(m, 2.3)
    assert m.lines["alrt"] == 0 and reg(m, 0x1A) >> 8 == HD | RI and reg(m, 0x0C) & ALRT
    put(m, 0x1A, RI << 8)                      # clears HD, keeps RI
    put(m, 0x0C, 0x9700 | (32 - 15))
    assert m.lines["alrt"] == 1 and reg(m, 0x1A) >> 8 == RI
    m.set_input("soc_pct", 10)
    at(m, 3)
    assert m.lines["alrt"] == 1                # below already


def test_voltage_and_change_alerts():
    m = gauge(cell_v=3.7, soc_pct=50)
    put(m, 0x14, 175 << 8 | 210)               # 3.5 V .. 4.2 V
    put(m, 0x0C, 0x975C)                       # ALSC
    at(m, 1.1)
    m.set_input("soc_pct", 49.5)
    at(m, 1.5)
    assert m.lines["alrt"] == 1
    m.set_input("soc_pct", 48.9)
    at(m, 2)
    assert reg(m, 0x1A) >> 8 == SC | RI
    m.set_input("cell_v", 3.4)
    at(m, 2.5)
    m.set_input("cell_v", 4.3)
    at(m, 3)
    assert reg(m, 0x1A) >> 8 == SC | VL | VH | RI


def test_hibernates_after_six_minutes_of_rest():
    m = gauge(cell_v=3.8)
    at(m, 359)
    assert reg(m, 6) == 0
    at(m, 361)
    assert reg(m, 6) == 0x1000
    m.set_input("cell_v", 3.7)                 # 100 mV: more than 60 mV
    at(m, 390)
    assert reg(m, 2) == round(3.8 / 78.125e-6)
    at(m, 361 + 45)
    assert reg(m, 2) == round(3.7 / 78.125e-6) and reg(m, 6) == 0
    put(m, 0x0A, 0)                            # never again
    at(m, 2000)
    assert reg(m, 6) == 0


def test_reset_by_command_and_by_voltage():
    m = gauge()
    put(m, 0x1A, 0)
    put(m, 0x0C, 0x971F)
    put(m, 0xFE, 0x5400)
    assert reg(m, 0x0C) == 0x971C and reg(m, 0x1A) == 0x0100
    put(m, 0x1A, 0x4000)                       # EnVR
    m.set_input("cell_v", 2.9)
    m.set_input("cell_v", 3.6)
    assert reg(m, 0x1A) >> 8 == VR | RI and m.lines["alrt"] == 0


def test_sleep_and_lenient():
    m = gauge(strict=False, soc_pct=42)
    assert reg(m, 4) == 42 * 256
    put(m, 6, 0x2000)
    put(m, 0x0C, 0x979C)
    m.set_input("soc_pct", 40)
    assert reg(m, 4) == 42 * 256
    put(m, 0x0C, 0x971C)
    assert reg(m, 4) == 40 * 256


def xfer(m, *tx):
    m.spi_select()
    out = [m.spi_exchange(b) for b in tx]
    m.spi_deselect()
    return out


def test_w25q32_is_busy_for_the_maximum_time():
    m = model.load("w25q32")
    for cmd, data, s in ((0x02, [0x12], 0.003), (0x20, [], 0.4), (0x52, [], 1.6), (0xD8, [], 2.0)):
        t = m.now = m.now + 1
        xfer(m, 0x06)
        xfer(m, cmd, 0, 0, 0, *data)
        assert xfer(m, 0x05, 0)[1] == 0x03
        assert xfer(m, 0x9F, 0)[1] == 0xFF and xfer(m, 0x03, 0, 0, 0, 0)[4] == 0xFF
        xfer(m, 0x06)                          # ignored too
        m.now = t + s - 1e-6
        assert xfer(m, 0x05, 0)[1] & 1
        m.now = t + s + 1e-6
        assert xfer(m, 0x05, 0)[1] == 0 and xfer(m, 0x9F, 0)[1] == 0xEF
        assert xfer(m, 0x03, 0, 0, 0, 0)[4] == (data or [0xFF])[0]


def test_the_first_charge_is_there_a_second_after_a_reset_at_any_time():
    for start in (0.2148, 0.2407, 0.3036, 1.2):   # added up in floats, four steps of 250 ms can end a hair before the second
        m = gauge(soc_pct=72)
        at(m, start)
        m.i2c_write(bytes([0xFE, 0x54, 0x00]))
        for k in range(1, 20):
            at(m, start + k * 0.05)
        assert reg(m, 0x04) == 0
        at(m, start + 1.01)
        assert reg(m, 0x04) == 72 * 256, start
