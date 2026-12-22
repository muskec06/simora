# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Parts and wiring list (S3-09b). Values: the rules in simora/bom.py and the parts' own parameters."""
import csv
import io

import pytest

from simora import bom

PARTS = [{"name": "lamp", "type": "led"}, {"name": "probe", "type": "ntc", "params": {"r_fixed": 4700}},
         {"name": "digit", "type": "sevenseg"}, {"name": "climate", "model": "dht22"}, {"name": "env", "model": "bme280"}]


@pytest.fixture(scope="module")
def bill():
    return bom.bill("blackpill", PARTS)


def item(b, name):
    return [i for i in b["items"] if i["item"] == name]


@pytest.mark.verino
def test_board_parts_and_the_small_parts_the_bench_needs(bill):
    assert bill["items"][0]["item"] == "BlackPill F411 board"
    assert item(bill, "LED")[0]["parts"] == ["lamp"]
    assert item(bill, "resistor 330 ohm")[0]["qty"] == 1 and "4 mA" in item(bill, "resistor 330 ohm")[0]["note"]
    assert [i["qty"] for i in item(bill, "resistor 330 ohm")] == [1, 8]   # LED, then the digit's 7 + dp
    assert item(bill, "resistor 4.7 k")[0]["parts"] == ["probe"]         # the part's own r_fixed
    assert item(bill, "NTC thermistor 10 k, beta 3950")[0]["qty"] == 1
    assert (bom.ohms(330), bom.ohms(4700), bom.ohms(1e6)) == ("330 ohm", "4.7 k", "1 M")
    assert item(bill, "resistor 10 k")[0]["parts"] == ["climate"]        # DHT22 pull-up


@pytest.mark.verino
def test_wires_say_what_sits_in_the_line(bill):
    via = {(w["part"], w["pin"]): w["via"] for w in bill["wires"]}
    assert via[("lamp", "A")] == "330 ohm in series" and via[("lamp", "K")] == ""
    assert via[("digit", "G")] == "330 ohm in series" and via[("digit", "COM")] == ""
    assert via[("climate", "DATA")] == "10 k pull-up to 3V3"
    assert {w["board"] for w in bill["wires"] if w["part"] == "env" and w["pin"] in ("SDA", "SCL")} == {"PB7", "PB6"}


@pytest.mark.verino
def test_csv_and_markdown(bill):
    rows = list(csv.DictReader(io.StringIO(bom.items_csv(bill))))
    assert rows[0]["item"] == "BlackPill F411 board" and sum(int(r["qty"]) for r in rows) == len(rows) - 2 + 9
    wires = list(csv.DictReader(io.StringIO(bom.wires_csv(bill))))
    assert len(wires) == len(bill["wires"]) and set(wires[0]) == {"part", "part pin", "board pin", "net", "in the line"}
    md = bom.markdown(bill, "Demo")
    assert md.startswith("# Demo") and "## Parts" in md and "## Wires" in md and "| 8 | resistor 330 ohm |" in md


def test_unknown_part_type_or_board_is_refused():
    with pytest.raises(ValueError):
        bom.bill("esp32c3", [{"name": "x", "type": "teleporter"}])
    with pytest.raises(ValueError, match="unknown board 'nope'"):
        bom.bill("nope", [])


@pytest.mark.verino
def test_mcp_tool():
    from simora.mcp import call_tool, tools
    assert "simora_bom" in [t["name"] for t in tools()]
    md = call_tool("simora_bom", {"board": "esp32c3", "parts": [{"name": "lamp", "type": "led"}]}, None)
    assert "ESP32-C3 DevKitM board" in md and "resistor 330 ohm" in md
