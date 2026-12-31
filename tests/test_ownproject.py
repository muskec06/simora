# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora app --project` (phase 31/04) without an engine or a browser: checks/own_page.py has both."""
import json
import re
from types import SimpleNamespace

import pytest
from test_init import elf

from simora import app, ownproject
from simora.appparts import resolve_parts
from simora.appsession import session_spec
from simora.hwcatalog import verino_dir
from simora.init import Stop


def project(tmp_path, chip="STM32F411CE", machine=40):
    return ownproject.OwnProject(elf(tmp_path / "their" / "build" / "x.elf", machine), None, chip, say=lambda s: None)


@pytest.mark.parametrize("p, board", [({"mcu": "stm32f411ceu6", "what": "x"}, "blackpill"), ({"mcu": "esp32c3", "what": "x", "pio_board": "esp32-c3-devkitm-1"}, "esp32c3"),
                                      ({"mcu": "stm32h743zit6", "what": "x"}, "nucleo_h743zi"), ({"mcu": "esp32s3", "what": "x", "pio_board": "seeed_xiao_esp32s3"}, "xiao_esp32s3")])
def test_the_page_shows_the_projects_board(p, board):
    assert ownproject.workbench_board(p) == board


def test_a_chip_without_a_board_on_the_page_is_said():
    with pytest.raises(Stop, match="simora init"):
        ownproject.workbench_board({"mcu": "stm32f405rg", "what": "their board"})


def test_the_firmwares_own_clock_and_console(tmp_path, monkeypatch):
    own = project(tmp_path)
    runs = []
    monkeypatch.setattr(ownproject, "listen", lambda p, b, w, s: runs.append(1) or {"uart": "usart6"})
    wiring = resolve_parts(own.board, [{"name": "key", "type": "button", "pin": "PB2"}], own={})
    for _ in range(2):
        own.ask(own.p, tmp_path)
        spec, _ = own.spec(own.p, session_spec(own.board, wiring["bus"], "x.elf", wiring["gpio"], files={}), {})
    b = spec["board"]
    assert b["uart"] == "usart6" and len(runs) == 1   # one short run for each build
    assert not {"systick_hz", "timer_hz", "timer_hz_apb2", "uart_hz"} & set(b)
    assert [g["pin"] for g in b["gpio_parts"] if g["name"] == "key"] == ["PB2"]


def test_a_silent_firmware_keeps_the_boards_usual_console(tmp_path, monkeypatch):
    def silent(*_):
        raise Stop("no line")
    monkeypatch.setattr(ownproject, "listen", silent)
    own = project(tmp_path)
    assert own.ask(own.p, tmp_path)["uart"] == ownproject.BOARDS[own.board]["board"]["uart"]


@pytest.mark.skipif(verino_dir() is None, reason="needs Verino's pin solver")
def test_the_workbench_itself_keeps_its_bus_pins():
    with pytest.raises(ValueError):
        resolve_parts("esp32c3", [{"name": "key", "type": "button", "pin": "GPIO4"}])


def test_the_users_pins_are_not_argued_with():
    taken = [{"name": "key", "type": "button", "pin": "GPIO4"}]   # the workbench's I2C pin on this board
    assert next(g for g in resolve_parts("esp32c3", taken, own={})["gpio"] if g["name"] == "key")["pin"] == "GPIO4"
    w = resolve_parts("esp32c3", [{"name": "lamp", "type": "led"}], own={})   # no solver: the firmware's pin is fixed
    assert w["open"] == ["lamp: choose the pin that your firmware uses"] and all(g["name"] != "lamp" for g in w["gpio"])
    with pytest.raises(ValueError, match="no pin GPIO45"):
        resolve_parts("esp32c3", [{"name": "lamp", "type": "led", "pin": "GPIO45"}], own={})
    with pytest.raises(ValueError, match="already"):
        resolve_parts("esp32c3", [*taken, {"name": "lamp", "type": "led", "pin": "GPIO4"}], own={})


def test_every_pin_offered_is_one_of_the_board():
    from simora.pins import fits
    for b in ownproject.BOARDS.values():
        assert all(fits(p, b["board"]) for p in ownproject.chip_pins(b["board"]))


def test_the_start_is_folded_away_and_the_app_is_not():
    hidden = re.compile(ownproject.BOOT)
    assert all(hidden.match(t) for t in ("ESP-ROM:esp32c3-api1-20210207", "I (24) boot: ESP-IDF", "I (110) main_task: Calling app_main()", ""))
    assert not any(hidden.match(t) for t in ("START 1", "I (120) own: START 1", "W (9) wifi:lost", "[E] mine", "boot counter: 3"))
    json.dumps(ownproject.BOOT)


def test_a_copy_of_an_idf_build_has_its_images(tmp_path):
    e = elf(tmp_path / "build" / "own.elf", 243)
    (e.parent / "bootloader").mkdir()
    (e.parent / "bootloader" / "bootloader.bin").write_bytes(b"b")
    (e.parent / "own.bin").write_bytes(b"a")
    (tmp_path / "secret").write_bytes(b"s")
    (e.parent / "flasher_args.json").write_text(json.dumps({"flash_files": {"0x0": "bootloader/bootloader.bin", "0x10000": "own.bin", "0x20000": "../secret"}}))
    copy = ownproject.take_firmware(e, tmp_path / "copy")
    assert copy.name == "firmware.elf" and (copy.parent / "bootloader" / "bootloader.bin").exists() and (copy.parent / "own.bin").exists()
    assert not (tmp_path / "secret2").exists() and not list(copy.parent.rglob("secret"))


@pytest.mark.parametrize("origin, status", [(None, 200), ("http://127.0.0.1:8765", 200), ("https://evil.example", 403)])
def test_another_sites_page_gets_nothing(origin, status):
    h = {"Host": "127.0.0.1:8765", **({"Origin": origin} if origin else {})}
    assert app._page(None, SimpleNamespace(headers=h, path="/")).status_code == status
    ws = app._page(None, SimpleNamespace(headers={**h, "Upgrade": "websocket"}, path="/"))
    assert (ws is None) == (status == 200)


def test_a_sensor_goes_to_the_bus_of_the_firmware(tmp_path, monkeypatch):
    own = project(tmp_path, "esp32c6", 243)
    parts = [{"name": "air", "model": "bme280", "address": 0x76}, {"name": "far", "model": "bme280", "address": 0x76, "bus": "i2c9"}]

    def session(buses):
        monkeypatch.setattr(ownproject, "listen", lambda p, b, w, scan: setattr(scan, "found", {"pins": {}, "buses": buses}) or {"uart": ""})
        own.heard.clear()
        wiring = resolve_parts(own.board, parts, own=own.ask(own.p, tmp_path)["buses"])
        return own.spec(own.p, session_spec(own.board, wiring["bus"], "x.elf", wiring["gpio"], files={}), {})
    spec, notes = session({"i2c0": {"sda": "GPIO2", "scl": "GPIO3"}, "spi2": {"sck": "GPIO6"}})   # not the workbench's GPIO6, GPIO7
    assert spec["board"]["buses"] == {"i2c0": {"sda": "GPIO2", "scl": "GPIO3"}, "spi2": {"sck": "GPIO6"}} and [q["bus"] for q in spec["board"]["parts"]] == ["i2c0", "i2c0"]
    assert not any("no I2C bus" in n for n in notes)
    assert own.about()["units"]["i2c0"]["sda"] == "GPIO2"
    wires = resolve_parts(own.board, parts[:1], own=own.now["buses"])["wires"]
    assert {w["board"] for w in wires if w["net"] in ("SDA", "SCL")} == {"GPIO2", "GPIO3"}
    spec, notes = session({})
    assert sum("no I2C bus" in n for n in notes) == 2   # twin: a firmware without a bus is told so


BUSES = {"spi2": {"sck": "GPIO6", "mosi": "GPIO7", "miso": "GPIO2", "cs": "GPIO10"}}


def test_each_connection_of_a_part_has_a_pin_of_its_own():
    lcd = {"name": "lcd", "model": "ili9341", "module": "generic_ili9341"}
    w = resolve_parts("esp32c3", [lcd, {"name": "far", "type": "keypad"}], own=BUSES)
    assert w["connections"]["lcd"] == ["cs", "dc"] and len(w["connections"]["far"]) > 4 and "lcd_dc: choose the pin that your firmware uses" in w["open"]
    w = resolve_parts("esp32c3", [dict(lcd, pins={"cs": "GPIO10", "dc": "GPIO3"}), {"name": "far", "model": "hcsr04", "pins": {"trig": "GPIO0", "echo": "GPIO1"}},
                                  {"name": "damp", "model": "dht22", "pins": {"data": "GPIO18"}}, {"name": "fan", "type": "fan4", "pins": {"pwm": "GPIO19", "tach": "GPIO8"}}], own=BUSES)
    parts = {q["name"]: q for q in w["bus"]}
    assert "open" not in w and (parts["lcd"]["bus"], parts["lcd"]["cs"], parts["lcd"]["dc"]) == ("spi2", "GPIO10", "GPIO3")
    assert parts["far"]["pins"] == {"trig": "GPIO0", "echo": "GPIO1"} and parts["damp"]["pin"] == "GPIO18"
    assert next(g for g in w["gpio"] if g["name"] == "fan")["pins"] == {"pwm": "GPIO19", "tach": "GPIO8"}
    assert {x["pin"] for x in w["gpio"] if x["type"].startswith("_spi")} == {"GPIO6", "GPIO7", "GPIO2"}
    assert "no SPI unit" in resolve_parts("esp32c3", [dict(lcd, pins={"cs": "GPIO10", "dc": "GPIO3"})], own={})["open"][0]   # twin: a firmware without one


def test_the_network_that_the_firmware_looks_for():
    board = {}
    assert "home" in ownproject.OwnProject._network(board, {"ssid": "home", "password": "secret-12", "port": 8080})
    assert board == {"wifi": {"ssid": "home", "password": "secret-12"}, "serve": [8080]}
    board = {}
    assert "simora-pass" in ownproject.OwnProject._network(board, {}) and board == {"serve": [80]}
    for bad in ({"ssid": "x" * 33}, {"ssid": "home", "password": "short"}, {"port": 70000}, {"port": "80; rm"}):
        with pytest.raises(Stop):
            ownproject.OwnProject._network({}, bad)


def test_software_spi_asks_for_its_wires(tmp_path):
    from simora.check import check
    tc = {"name": "tc", "model": "max31855", "module": "generic_max31855"}
    w = resolve_parts("esp32c3", [tc], own={})   # the firmware set up no SPI unit
    assert w["connections"]["tc"] == ["cs", "sck", "mosi", "miso"] and any("drives the wires itself" in o for o in w["open"])
    pins = {"cs": "GPIO4", "sck": "GPIO5", "miso": "GPIO3"}
    two = [dict(tc, pins=pins), dict(tc, name="cold", pins=dict(pins, cs="GPIO6"))]   # two on the same wires
    w = resolve_parts("esp32c3", two, own={})
    assert "open" not in w and [(q["bus"], q["cs"], q["pins"]) for q in w["bus"]] == [("spi", c, {"sck": "GPIO5", "miso": "GPIO3"}) for c in ("GPIO4", "GPIO6")]
    spec = session_spec("esp32c3", w["bus"], "x.elf", w["gpio"], files={})
    (tmp_path / "x.elf").write_bytes(b"")
    (tmp_path / "s.yaml").write_text(json.dumps({**{k: v for k, v in spec.items() if k != "live"}, "steps": [{"expect": {"uart": "x"}}]}))
    assert not check(tmp_path / "s.yaml")[2]
    assert "pins" not in resolve_parts("esp32c3", [dict(tc, pins=pins)], own=BUSES)["bus"][0]   # with a unit its own pins count
    assert any("too fast" in o for o in resolve_parts("esp32c6", [dict(tc, pins=pins)], own={})["open"])


IMU = {"name": "imu", "model": "mpu6050", "module": "generic_mpu6050", "address": 0x68}


def test_software_i2c_on_pins_of_choice(tmp_path):
    from simora.check import check
    hand = dict(IMU, bus="i2c")
    w = resolve_parts("nucleo_f411re", [hand], own={})
    assert w["connections"]["imu"] == ["sda", "scl"] and any("choose its SDA and SCL" in o for o in w["open"])
    pins = {"sda": "PB4", "scl": "PB5"}
    two = [dict(hand, pins=pins), {"name": "oled", "model": "ssd1306", "address": 0x3C, "bus": "i2c", "pins": pins}]   # two on the same wires
    for own in ({}, {"i2c1": {"sda": "PB7", "scl": "PB6"}}):   # beside a unit of the chip too
        w = resolve_parts("nucleo_f411re", [*two, dict(IMU, name="far")], own=own)
        assert "open" not in w and [(q.get("bus"), q.get("pins")) for q in w["bus"][:2]] == [("i2c", pins)] * 2 and "pins" not in w["bus"][2]
        at = {(x["part"], x["net"]): x["board"] for x in w["wires"]}
        assert at["imu", "SDA"] == at["oled", "SDA"] == "PB4" and at["imu", "SCL"] == "PB5" and at["far", "SDA"] == ("PB7" if own else "PB9")   # the header's SDA where no unit is set up
    spec = session_spec("nucleo_f411re", w["bus"], "x.elf", w["gpio"], files={})
    (tmp_path / "x.elf").write_bytes(b"")
    (tmp_path / "s.yaml").write_text(json.dumps({**{k: v for k, v in spec.items() if k != "live"}, "steps": [{"expect": {"uart": "x"}}]}))
    assert not check(tmp_path / "s.yaml")[2]
    assert "pins" not in resolve_parts("nucleo_f411re", [dict(IMU, pins=pins)], own={"i2c1": pins})["bus"][0]   # with a unit its own pins count
    assert any("too fast" in o for o in resolve_parts("esp32c6", [dict(hand, pins={"sda": "GPIO4", "scl": "GPIO5"})], own={})["open"])
    for bad, why in ((dict(pins, scl="PB4"), "both PB4"), (dict(pins, scl="PK9"), "no pin PK9")):
        with pytest.raises(ValueError, match=why):
            resolve_parts("nucleo_f411re", [dict(hand, pins=bad)], own={})
    with pytest.raises(ValueError, match="already"):   # a pin that another part has
        resolve_parts("nucleo_f411re", [dict(hand, pins=pins), {"name": "led", "type": "led", "pin": "PB5"}], own={})


def test_pins_that_look_like_software_i2c():
    from simora.pinscan import hand_i2c
    drain = {"PB4": "output, open drain", "PB5": "output, open drain", "PC13": "output"}
    assert hand_i2c(drain, {}) == hand_i2c(drain, {"i2c1": {}}) == ["PB4", "PB5"]
    assert hand_i2c({"PB4": "output", "PB5": "output"}, {}) == ["PB4", "PB5"]
    assert hand_i2c({"PB4": "output", "PB5": "output"}, {"i2c1": {}}) == hand_i2c({"PB4": "output", "PB5": "output", "PA0": "input"}, {}) == []
