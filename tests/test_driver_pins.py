# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The pins that verino-drivers' manifests name are those that the workbench wires to the same part, so the two cannot drift apart."""
import json
import os
from pathlib import Path

import pytest

from simora import gpioparts, hwcatalog
from simora.appparts import connections

SIMPLE = {"hc165": "shift165", "keypad": "keypad", "tm1637": "tm1637", "ws2812": "ws2812"}   # no chip model: a simple part of the page
MODEL = {"dht": "dht22", "w25q": "w25q32", "tft": "st7789"}   # the others have the driver's name


def _manifests() -> dict:
    root = Path(os.environ["VERINO_DRIVERS_DIR"]) / "drivers"
    return {f.parent.name: json.loads(f.read_text())["verino"] for f in sorted(root.glob("*/library.json"))}


def _pins(v: dict) -> tuple:
    """(names of the pins that a driver needs, of those it can do without)."""
    may = {k for k, x in v["pins"].items() if isinstance(x, dict) and x.get("optional")}
    return set(v["pins"]) - may, may


@pytest.mark.verino
@pytest.mark.skipif(not os.environ.get("VERINO_DRIVERS_DIR"), reason="needs verino-drivers")
def test_the_workbench_wires_what_the_driver_takes():
    drivers, buses = {k: v for k, v in _manifests().items() if v.get("pins")}, hwcatalog.model_buses()
    assert len(drivers) >= 19
    for name, v in drivers.items():
        need, may = _pins(v)
        if name in SIMPLE:
            if SIMPLE[name] not in gpioparts.MULTI:
                assert len(need) == 1, name
                continue
            wired = set(connections({"type": SIMPLE[name]}))
        else:
            model = MODEL.get(name, name)
            assert model in buses, f"{name}: no model {model}"
            wired = set(connections({"model": model}))
        if len(need) == len(wired) == 1:   # one data line: its name says nothing
            continue
        assert need <= wired <= need | may, f"{name}: the driver takes {sorted(need)} and may take {sorted(may)}, the page wires {sorted(wired)}"
