# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Boards and modules from Verino's chipdata, filtered to what Simora simulates (S3-04b)."""
import pytest

from simora import hwcatalog
from simora.app import BOARDS, catalog

need_verino = pytest.mark.skipif(hwcatalog.verino_dir() is None, reason="no Verino checkout (VERINO_DIR)")


@need_verino
def test_every_verino_module_is_simulated():
    mods = {m["id"]: m for m in hwcatalog.modules()}
    assert hwcatalog.modules.problems == []
    assert mods["adafruit_bme280"]["address"] == 0x77 and 0x76 in mods["adafruit_bme280"]["address_options"]
    assert mods["generic_bme280"]["pins"] is None          # no invented labels for no-name boards


@need_verino
def test_workbench_boards_have_verino_data():
    cat = catalog()
    for b in cat["boards"]:
        assert b["hw"] is not None, b["id"]
    bp = next(b for b in cat["boards"] if b["id"] == "blackpill")
    assert {"pin": "PC13", "part": "led", "active": "low", "name": "LED"} in bp["hw"]["onboard"]
    assert any(m["id"] == "adafruit_sht31" for m in cat["modules"])


BUSES = {"bme280": {"i2c": {"addresses": [0x76, 0x77]}}}
GOOD = {"chip": "bme280", "bus": "i2c", "address": 0x77, "address_options": {0x76: "SDO to GND"}}


def test_good_module():
    assert hwcatalog.module_problem(GOOD, BUSES) is None


@pytest.mark.parametrize("change, error", [
    ({"chip": "bmp999"}, "not a Simora model"),
    ({"bus": "spi"}, "has no spi bus"),
    ({"address": 0x40}, "is not one model"),
    ({"address_options": {0x78: "x"}}, "is not one model"),
])
def test_unsimulated_module_twins(change, error):
    assert error in hwcatalog.module_problem(dict(GOOD, **change), BUSES)


def test_board_ids_map_to_verino_files():
    assert all("verino" in b for b in BOARDS.values())
