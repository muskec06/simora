# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""LabWired's BME280 device file (MIT, (c) 2026 Andrii Shylenko) read through simora.labwired must decode,
with Bosch's compensation formulas, to the same measurements as Simora's own model."""
import struct
import pytest
from simora import labwired
from simora.model import load as mload

pytestmark = pytest.mark.skipif(not (labwired.devices_dir() / "bme280.yaml").exists(), reason="LabWired checkout absent")


def measure(d):
    d.i2c_write(bytes([0xF2, 1])); d.i2c_write(bytes([0xF4, 0x27]))
    d.i2c_write(bytes([0x88])); c = d.i2c_read(26)
    d.i2c_write(bytes([0xE1])); h = d.i2c_read(7)
    d.i2c_write(bytes([0xF7])); r = d.i2c_read(8)
    T1, T2, T3, P1, P2, P3, P4, P5, P6, P7, P8, P9 = struct.unpack("<HhhHhhhhhhhh", c[:24])
    H1 = c[25]; H2 = struct.unpack("<h", h[0:2])[0]; H3 = h[2]
    H4 = (h[3] << 4) | (h[4] & 15); H4 = H4 - 4096 if H4 > 2047 else H4
    H5 = (h[5] << 4) | (h[4] >> 4); H5 = H5 - 4096 if H5 > 2047 else H5
    H6 = struct.unpack("b", bytes([h[6]]))[0]
    p = (r[0] << 12) | (r[1] << 4) | (r[2] >> 4); t = (r[3] << 12) | (r[4] << 4) | (r[5] >> 4); hh = (r[6] << 8) | r[7]
    v1 = ((t / 16384 - T1 / 1024) * T2); v2 = (t / 131072 - T1 / 8192) ** 2 * T3; tf = v1 + v2
    temp = tf / 5120
    a = tf / 2 - 64000; b = a * a * P6 / 32768; b += a * P5 * 2; b = b / 4 + P4 * 65536
    a = (P3 * a * a / 524288 + P2 * a) / 524288; a = (1 + a / 32768) * P1
    pr = 1048576 - p; pr = (pr - b / 4096) * 6250 / a
    pr += (P9 * pr * pr / 2147483648 + pr * P8 / 32768 + P7) / 16
    x = tf - 76800
    x = (hh - (H4 * 64 + H5 / 16384 * x)) * (H2 / 65536 * (1 + H6 / 67108864 * x * (1 + H3 / 67108864 * x)))
    x *= 1 - H1 * x / 524288
    return round(temp, 1), round(pr / 100), round(max(0, min(100, x)))


def test_same_readings_default():
    a, b = labwired.load("bme280"), mload("bme280")
    b.strict = False   # compensation only
    b.set_input("temperature_c", 25); b.set_input("humidity_pct", 50); b.set_input("pressure_pa", 101325)
    ra, rb = measure(a), measure(b)
    assert ra == (25.0, 1013, 50)
    assert abs(ra[0] - rb[0]) <= 0.1 and abs(ra[1] - rb[1]) <= 1 and abs(ra[2] - rb[2]) <= 1, (ra, rb)


@pytest.mark.parametrize("t,h", [(-10, 20), (0, 90), (37.5, 35)])
def test_same_readings_moved(t, h):
    a, b = labwired.load("bme280"), mload("bme280")
    b.strict = False   # compensation only
    a.inputs.update(temperature=t, humidity=h); a._derive()
    b.set_input("temperature_c", t); b.set_input("humidity_pct", h)
    ra, rb = measure(a), measure(b)
    assert abs(ra[0] - t) < 0.1 and abs(rb[0] - t) < 0.1 and abs(ra[2] - h) <= 1 and abs(rb[2] - h) <= 1


def test_survey_counts():
    s = labwired.survey(labwired.devices_dir())
    assert "bme280" in s["ok"] and s["refused"]


def test_scenario_part_resolves():
    from simora import model
    d = model.load("labwired.bme280")
    assert d.addresses == [0x76] and "temperature" in d.spec["inputs"]
