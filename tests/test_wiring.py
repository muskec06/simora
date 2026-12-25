# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Workbench parts -> pins (S3-04b step 4): modules, simple parts, Verino's pin solver, include/pins.h."""
import pytest

from simora import hwcatalog
from simora.agent import TOOLS
from simora.app import Bench, pin_id, resolve_parts

need_verino = pytest.mark.skipif(hwcatalog.verino_dir() is None, reason="no Verino checkout (VERINO_DIR)")


def test_pin_ids():
    assert (pin_id("GPIO9"), pin_id("PA0"), pin_id("PB7"), pin_id("PC13")) == (9, 0, 23, 45)
    with pytest.raises(ValueError):
        pin_id("D4")


@need_verino
def test_solver_wires_esp_parts_and_pins_h_names_them():
    w = resolve_parts("esp32c3", [{"name": "env", "module": "adafruit_bme280", "address": 0x76},
                                  {"name": "lamp", "type": "led"}, {"name": "knob", "type": "pot"}])
    pins = {g["name"]: g["pin"] for g in w["gpio"]}
    assert pins["boot"] == "GPIO9"                                  # the board's own button
    assert pins["lamp"] not in ("GPIO4", "GPIO5", "GPIO9") and pins["knob"] in {f"GPIO{n}" for n in range(5)}
    assert w["bus"] == [{"name": "env", "model": "bme280", "address": 0x76, "module": "adafruit_bme280"}]
    assert "constexpr vr::PinId LAMP = " in w["pins_h"] and "ENV_ADDR = 0x76" in w["pins_h"]


@need_verino
def test_stm32_keeps_given_pins_and_adds_board_parts():
    w = resolve_parts("blackpill", [{"name": "lamp", "type": "led", "pin": "PB0"}])
    assert {(g["name"], g["pin"]) for g in w["gpio"]} == {("lamp", "PB0"), ("led", "PC13"), ("key", "PA0")}
    assert "LED = 45;" in w["pins_h"]


@need_verino
def test_stm32_auto_pins_come_from_the_solver():   # Verino tools/pins_stm32.py
    w = resolve_parts("blackpill", [{"name": "lamp", "type": "led"}, {"name": "servo", "type": "servo"},
                                    {"name": "pot", "type": "pot"}, {"name": "room", "model": "dht22", "bus": "pin"}])
    pins = {g["name"]: g["pin"] for g in w["gpio"]}
    assert len(set(pins.values())) == len(pins) and not set(pins.values()) & {"PB7", "PB6", "PA9", "PA10", "PA11", "PA12"}
    assert "POT = " in w["pins_h"] and "ROOM = " in w["pins_h"]
    assert resolve_parts("blackpill", [{"name": "lamp", "type": "led"}])["pins_h"] == \
        resolve_parts("blackpill", [{"name": "lamp", "type": "led"}])["pins_h"]


@need_verino
@pytest.mark.parametrize("board, parts, error", [
    ("esp32", [{"name": "x", "module": "adafruit_bme280", "address": 0x40}], "answers on 0x77 or 0x76"),
    ("esp32", [{"name": "x", "module": "nope"}], "unknown module"),
    ("blackpill", [{"name": "x", "type": "led", "pin": "PB7"}], "already i2c_sda"),
    ("blackpill", [{"name": "x", "type": "pot", "pin": "PB12"}], "no ADC input"),
    ("blackpill", [{"name": "x", "type": "led", "pin": "PA12"}], "USB"),
    ("blackpill", [{"name": "a", "type": "servo", "pin": "PA5"}, {"name": "b", "type": "buzzer", "pin": "PA15"}],
     "no free timer channel"),
    ("esp32", [{"name": "x", "type": "led"}, {"name": "x", "type": "pot"}], "unique"),
    ("esp32", [{"name": "x", "type": "lamp"}], "not one of"),
    ("esp32c3", [{"name": "x", "type": "led", "pin": "GPIO20"}], "UART"),
])
def test_wiring_refusals(board, parts, error):
    with pytest.raises(ValueError, match=error):
        resolve_parts(board, parts)


def test_every_assistant_tool_is_a_bench_method():
    for t in TOOLS:
        assert hasattr(Bench, "tool_" + t["name"]), t["name"]


@need_verino
def test_wires_follow_signals_power_jumpers_and_active_level():
    w = resolve_parts("esp32c3", [{"name": "env", "module": "adafruit_bme280", "address": 0x76},
                                  {"name": "lamp", "type": "led", "params": {"active": "low"}},
                                  {"name": "arm", "type": "servo"}, {"name": "knob", "type": "pot"}])
    got = {(x["part"], x["pin"]): x["board"] for x in w["wires"]}
    assert got[("env", "SDI")] == "GPIO4" and got[("env", "SCK")] == "GPIO5"
    assert got[("env", "SDO")] == "GND"                        # 0x76: "SDO to GND"
    assert got[("lamp", "A")] == "3V3" and got[("lamp", "K")] == w["gpio"][0]["pin"]   # active low: sinks
    assert got[("arm", "V+")] == "5V"                          # the DevKitM-1 header has 5V
    assert not any(x["part"] == "boot" for x in w["wires"])    # on the board: no wires
    w77 = resolve_parts("esp32c3", [{"name": "env", "module": "adafruit_bme280"}])
    assert ("env", "SDO") not in {(x["part"], x["pin"]) for x in w77["wires"]}   # default 0x77: SDO open


@need_verino
def test_single_wire_sensor_gets_a_pin_and_runs_on_it():
    w = resolve_parts("esp32", [{"name": "room", "module": "generic_dht22", "model": "dht22",
                                 "set": {"humidity_pct": 40}}])
    q = next(p for p in w["bus"] if p["name"] == "room")
    assert q["bus"] == "pin" and q["pin"].startswith("GPIO") and q["set"] == {"humidity_pct": 40}
    assert f"ROOM = {q['pin'][4:]};   // dht22" in w["pins_h"]
    assert {(x["pin"], x["board"]) for x in w["wires"] if x["part"] == "room"} == {
        ("VCC", "3V3"), ("DATA", q["pin"]), ("GND", "GND")}


@need_verino
def test_two_pin_sensor_gets_both_pins():
    w = resolve_parts("esp32c3", [{"name": "sonar", "module": "generic_hcsr04", "model": "hcsr04"}])
    q = next(p for p in w["bus"] if p["name"] == "sonar")
    assert q["bus"] == "pin" and set(q["pins"]) == {"trig", "echo"} and q["pins"]["trig"] != q["pins"]["echo"]
    assert "SONAR_TRIG = " in w["pins_h"] and "SONAR_ECHO = " in w["pins_h"]
    got = {(x["part"], x["pin"]): x["board"] for x in w["wires"]}
    assert got[("sonar", "TRIG")] == q["pins"]["trig"] and got[("sonar", "VCC")] == "5V"


@need_verino
def test_five_volt_parts_get_a_note():
    w = resolve_parts("esp32c3", [{"name": "sonar", "module": "generic_hcsr04", "model": "hcsr04"},
                                  {"name": "lcd", "module": "generic_lcd1602", "model": "lcd1602"}])
    assert any(n.startswith("sonar: the HC-SR04 runs on 5 V") for n in w["notes"])
    assert any(n.startswith("lcd: an LCD backpack") for n in w["notes"])


@need_verino
@pytest.mark.parametrize("board, bus, clk", [("blackpill", "spi1", "PA5"), ("esp32c3", "spi2", "GPIO6"), ("esp32", "spi3", "GPIO18")])
def test_spi_parts_get_a_bus_and_a_chip_select(board, bus, clk):
    w = resolve_parts(board, [{"name": "eth", "model": "w5500"}])
    eth = next(q for q in w["bus"] if q["name"] == "eth")
    pins = {g["name"]: g["pin"] for g in w["gpio"]}
    assert eth["bus"] == bus and eth["cs"] == pins["eth_cs"] and pins["spi_clk"] == clk
    assert "SPI_PORT = " in w["pins_h"] and "ETH_CS = " in w["pins_h"]
    from simora.app import BOARDS
    with pytest.raises(ValueError, match="i2c_sda|I2C SDA|used"):   # the chip select may not take the I2C data pin
        resolve_parts(board, [{"name": "eth", "model": "w5500", "cs": BOARDS[board]["i2c_pins"][0]}])


@need_verino
@pytest.mark.parametrize("board", ["blackpill", "esp32", "esp32c3", "esp32c5", "esp32c6"])
def test_a_colour_display_with_a_touch_panel(board):
    w = resolve_parts(board, [{"name": "screen", "model": "ili9341"}, {"name": "panel", "model": "xpt2046", "int": True}])
    screen, panel = w["bus"]
    pins = {g["name"]: g["pin"] for g in w["gpio"]}
    assert screen["dc"] == pins["screen_dc"] and panel["lines"] == {"penirq": pins["panel_int"]}
    assert screen["bus"] == panel["bus"] and len({screen["cs"], panel["cs"], screen["dc"], pins["panel_int"]}) == 4
    assert "SCREEN_DC = " in w["pins_h"] and "PANEL_INT = " in w["pins_h"]
    got = {(x["part"], x["pin"]): x["board"] for x in w["wires"]}
    assert got[("screen", "D/C")] == screen["dc"] and got[("panel", "PENIRQ")] == pins["panel_int"]
    assert got[("panel", "MISO")] == pins["spi_miso"] and ("panel", "D/C") not in got


def test_ethernet_sessions_get_a_broker(tmp_path):
    from simora.app import session_file, catalog
    import yaml
    spec = yaml.safe_load(session_file("blackpill", [{"name": "eth", "model": "w5500", "bus": "spi1", "cs": "PA4"}],
                                       tmp_path / "f.elf", tmp_path).read_text())
    assert spec["services"] == {"mqtt": {}, "http": {"routes": []}}
    ex = {e["id"]: e for e in catalog()["examples"]}
    assert "vr::net::W5500" in ex["w5500_mqtt"]["app"] and "blackpill" in ex["w5500_mqtt"]["boards"]


@pytest.mark.verino
def test_morpho_pins_get_a_note():
    from simora.app import resolve_parts
    w = resolve_parts("nucleo_l476rg", [{"name": "x", "type": "led", "pin": "PC10"}])
    assert "PC10 is on the ST morpho connector CN7 pin 1" in w["notes"]
    w = resolve_parts("nucleo_l476rg", [{"name": "x", "type": "led", "pin": "PA6"}])   # twin: an Arduino pin
    assert not any("morpho" in n for n in w["notes"])


@pytest.mark.verino
def test_spi_parts_are_wired():
    from simora.app import resolve_parts
    w = resolve_parts("blackpill", [{"name": "eth", "model": "w5500"}])
    got = {x["pin"]: x["board"] for x in w["wires"] if x["part"] == "eth"}
    assert got == {"VCC": "3V3", "GND": "GND", "SCK": "PA5", "MOSI": "PA7", "MISO": "PA6", "CS": "PB2"}
    w = resolve_parts("blackpill", [{"name": "tft", "model": "st7789"}])   # twin: a display is written only
    assert "MISO" not in {x["pin"] for x in w["wires"] if x["part"] == "tft"}


@need_verino
def test_a_motor_driver_chip_wires_its_fault_line():
    w = resolve_parts("blackpill", [{"name": "belt", "model": "drv8830", "int": True}])
    pin = next(g["pin"] for g in w["gpio"] if g["name"] == "belt_int")
    assert w["bus"][0]["lines"] == {"faultn": pin} and "BELT_INT = " in w["pins_h"]
    assert {(x["part"], x["pin"]): x["board"] for x in w["wires"]}[("belt", "FAULTn")] == pin
    assert any("FAULTn is open drain" in n for n in w["notes"]) and any("feeds the motor" in n for n in w["notes"])
