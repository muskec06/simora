# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""docs/driver-faults.md covers every driver on a bus, and the models behave as the parts do without power or data."""
import importlib.util
import os
import re
from pathlib import Path

import pytest

from simora.model import load

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("driver_faults", ROOT / "checks" / "driver_faults.py")
df = importlib.util.module_from_spec(spec)
spec.loader.exec_module(df)


@pytest.mark.skipif(not os.environ.get("VERINO_DRIVERS_DIR"), reason="needs verino-drivers")
def test_every_bus_driver_is_covered():
    assert df.missing((ROOT / "spikes/driver-faults/src/app.cpp").read_text()) == []
    assert "bme280" in df.missing("")   # the check itself finds a gap


def test_the_page_has_every_driver_of_the_firmware_without_a_gap():
    names = set(re.findall(r'^    \{"(\w+)", \[\]', (ROOT / "spikes/driver-faults/src/app.cpp").read_text(), re.M))
    text = df.PAGE.read_text()
    assert len(names) > 30 and names == set(re.findall(r"^\| `(\w+)` \| error \| (?:by itself|with begin)", text, re.M))


def test_a_value_from_an_unplugged_part_is_a_gap():
    log = "F1 x ok 5\nF2 x ok 5\nF2b x err 0\nF3 x ok 5\nF3 x took 7 ms\nF4 x wrong 3 refused 1\n"
    assert "| **a value** | by itself, 7 ms | by itself, 7 ms | 3 / 1 |" in df.page({"blackpill": (df.rows(log), df.late(log))})
    assert df.gaps(df.rows(log), df.late(log)) == ["x"]
    assert df.late("F3b x ok 5\nF3 x took 7020 ms\n") == {}   # only begin() helped


def test_a_board_where_a_driver_answers_otherwise_is_named():
    log = "F1 x ok 5\nF2 x err 0\nF2b x err 0\nF3 x ok 5\nF3 x took 7 ms\nF4 x wrong 0 refused 1\n"
    run, other = [(df.rows(t), df.late(t)) for t in (log, log.replace("F2 x err", "F2 x ok"))]
    text = "\n".join(df.others({"blackpill": run, "esp32": other, "esp32c3": run}))
    assert "- ESP32: different: x" in text and "- ESP32-C3: all 1 drivers the same; the slowest is back after 7 ms" in text


@pytest.mark.parametrize("name", ["lis3dh", "lis2dw12"])
def test_an_accelerometer_measures_nothing_in_power_down(name):
    m = load(name)
    m.set_input("z_mg", 600)
    m.i2c_write(bytes([0xA8 if name == "lis3dh" else 0x28]))
    assert m.i2c_read(6) == bytes(6)


def test_scd4x_refuses_a_read_without_data():
    m = load("scd4x")
    m.i2c_write(bytes([0xEC, 0x05]))
    assert m.i2c_read_nack()
    m.i2c_write(bytes([0x21, 0xB1]))
    m.now = 6.0
    m.i2c_write(bytes([0xEC, 0x05]))
    assert not m.i2c_read_nack()
    m.i2c_write(bytes([0xEC, 0x05]))   # read out once
    assert m.i2c_read_nack()
