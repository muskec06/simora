# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Workbench (S3-05): what the client may send, and the session file built from it."""
import re
from pathlib import Path

import pytest
import yaml

from simora.app import BOARDS, catalog, session_file, write_project


def test_catalog_has_a_template_per_board():
    c = catalog()
    assert {b["id"] for b in c["boards"]} == set(BOARDS)
    assert all("VR_APP" in b["template"] for b in c["boards"]) and any(m["name"] == "bme280" for m in c["models"])


@pytest.mark.parametrize("files", [{}, {"src/main.cpp": "x"}, {"src/app.cpp": "x", "platformio.ini": "y"},
                                   {"src/app.cpp": "x", "src/../../etc": "y"}, {"src/app.cpp": "x", "lib/a.h": "y"}])
def test_write_project_refuses(files, tmp_path):
    with pytest.raises(ValueError):
        write_project(files, tmp_path / "p")


def test_write_project_replaces_old_files(tmp_path):
    write_project({"src/app.cpp": "a", "include/x.h": "b"}, tmp_path / "p")
    write_project({"src/app.cpp": "c"}, tmp_path / "p")
    assert (tmp_path / "p/src/app.cpp").read_text() == "c" and not (tmp_path / "p/include/x.h").exists()


@pytest.mark.verino
def test_web_files_become_a_gzip_asset_header(tmp_path):
    import gzip, re
    page = "<!doctype html><title>Verino live</title>" + "<p>row</p>" * 50
    write_project({"src/app.cpp": "a", "web/index.html": page}, tmp_path / "p")
    h = (tmp_path / "p/include/web_assets.h").read_text()
    gz = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", h.split("index_html[] =")[1].split("};")[0]))
    assert gzip.decompress(gz).decode() == page and 'index_html_type[] = "text/html; charset=utf-8"' in h
    write_project({"src/app.cpp": "a"}, tmp_path / "p")   # twin: no web/, no header
    assert not (tmp_path / "p/include/web_assets.h").exists()


def test_dashboard_examples_carry_their_page():
    ex = {e["id"]: e for e in catalog()["examples"]}
    for k in ("dashboard_esp", "dashboard_w5500"):
        assert "<title>Verino live</title>" in ex[k]["web"]["web/index.html"] and "web.asset(" in ex[k]["app"]


def test_session_file_puts_parts_on_the_board_bus(tmp_path):
    spec = yaml.safe_load(session_file("blackpill", [{"name": "env", "model": "bme280", "address": 0x76}],
                                       tmp_path / "fw.elf", tmp_path).read_text())
    assert spec["live"] is True and spec["board"]["platform"] == "stm32:STM32F411CE"
    assert spec["board"]["parts"][0]["bus"] == "i2c1"


def test_no_stm32_fixes_the_clocks():
    """An STM32 follows the clocks that the firmware sets, a fixed value would hide a wrong setup."""
    fixed = {n: b["board"] for n, b in BOARDS.items() if {"systick_hz", "timer_hz", "timer_hz_apb2"} & set(b["board"])}
    assert set(fixed) == {"nrf52840_dk"}   # its core has one clock
    ini = (Path(__file__).parents[1] / "simora/buildbase/platformio.ini").read_text()
    assert "VR_MCUX_GPT_HZ=32000u" in ini and "VR_MCUX_SYSTICK_HZ" not in ini


def test_network_apps_on_esp_boards_get_qemu_ethernet_and_the_broker(tmp_path):
    from simora.app import wants_network
    app = {"src/app.cpp": "vr::net::begin({\"\", \"\"});"}
    assert wants_network("esp32c3", app, [])
    # twins: no vr::net, an STM32 board, or a W5500 that carries the network itself
    assert not wants_network("esp32c3", {"src/app.cpp": "int x;"}, [])
    assert not wants_network("blackpill", app, [])
    assert not wants_network("esp32", app, [{"name": "eth", "model": "w5500"}])
    spec = yaml.safe_load(session_file("esp32", [], tmp_path / "fw.elf", tmp_path, network=True).read_text())
    assert spec["board"]["network"] == "user" and spec["services"] == {"mqtt": {}, "http": {"routes": []}}
    assert "network" not in yaml.safe_load(session_file("esp32", [], tmp_path / "fw.elf", tmp_path).read_text())["board"]


def test_ble_apps_on_esp_boards_get_the_controller(tmp_path):
    from simora.app import wants_ble
    assert wants_ble("esp32s3", {"src/app.cpp": "vr::ble::begin(\"x\");"})
    assert not wants_ble("esp32s3", {"src/app.cpp": "int x;"}) and not wants_ble("blackpill", {"src/app.cpp": "vr::ble::begin(\"x\");"})
    spec = yaml.safe_load(session_file("esp32", [], tmp_path / "fw.elf", tmp_path, ble=True).read_text())
    assert spec["services"] == {"ble": {}} and "network" not in spec["board"]


def test_server_apps_get_their_port_served(tmp_path):
    from simora.app import server_port
    assert server_port({"src/app.cpp": "vr::net::TcpServer web;\n web.begin(8080);"}) == 8080
    assert server_port({"src/app.cpp": "vr::net::TcpServer web;"}) == 80 and server_port({"src/app.cpp": "x"}) is None
    spec = yaml.safe_load(session_file("esp32", [], tmp_path / "fw.elf", tmp_path, network=True, serve=80).read_text())
    assert spec["board"]["serve"] == [80]
    # twin: without a network there is nothing to forward to
    assert "serve" not in yaml.safe_load(session_file("esp32", [], tmp_path / "fw.elf", tmp_path, serve=80).read_text())["board"]


def test_industrial_buses_come_from_the_source():
    from simora.app import wants_buses
    can = {"src/app.cpp": "vr::Can can{vr::CanBus{0, 4, 5}, 500000};"}
    mb = {"src/app.cpp": "vr::Uart uart{vr::UartBus{1, 7, 8}, 9600};\nvr::Rs485 bus{uart, 10};\nvr::modbus::Master mb{bus};"}
    assert wants_buses("esp32c3", can) == {"can": {}}
    assert wants_buses("nucleo_f446re", can) == {"can": {}}
    got = wants_buses("esp32c3", mb)
    assert got["modbus"]["uart"] == 1 and got["modbus"]["devices"]["meter"]["unit"] == 1
    assert (got["modbus"]["baud"], got["modbus"]["de"]) == (9600, "GPIO10")
    named = {"src/app.cpp": mb["src/app.cpp"].replace("10}", "pins::RS485_DE}"), "include/pins.h": "constexpr vr::PinId RS485_DE = 1 * 16 + 1;"}
    assert wants_buses("blackpill", named)["modbus"]["de"] == "PB1"
    assert "de" not in wants_buses("blackpill", {"src/app.cpp": mb["src/app.cpp"].replace("10}", "pin()}")})["modbus"]   # twin: not said plainly
    assert wants_buses("mimxrt1064_evk", mb)["modbus"]["de"] == "GPIO1_IO10"
    assert "baud" not in wants_buses("esp32c6", mb)["modbus"]                                                          # esp-emulator's UART has no time
    assert wants_buses("esp32c3", {"src/app.cpp": "vr::Uart gps{vr::UartBus{1, 7, 8}, 9600};"}) == {}   # twin: no bus asked for
    with pytest.raises(ValueError, match="no CAN controller"):   # twin: the F411 has none
        wants_buses("blackpill", can)
    with pytest.raises(ValueError, match="UartBus"):             # twin: the meter's UART cannot be found
        wants_buses("esp32c3", {"src/app.cpp": "vr::modbus::Master mb{bus};"})


def test_session_file_carries_the_buses(tmp_path):
    import yaml
    from simora.app import session_file
    p = session_file("esp32c3", [], tmp_path / "fw.elf", tmp_path, buses={"can": {}})
    assert yaml.safe_load(p.read_text())["services"] == {"can": {}}
    p = session_file("esp32c3", [], tmp_path / "fw.elf", tmp_path)
    assert "services" not in yaml.safe_load(p.read_text())


def test_board_info_works_for_module_boards():
    import asyncio
    from simora.app import Bench
    info = asyncio.run(Bench.tool_board_info(object.__new__(Bench), "esp32c3-mini1"))   # template module.cpp
    assert "VR_APP" in info["starter_app"] and info["industrial"]["can"]
    assert not asyncio.run(Bench.tool_board_info(object.__new__(Bench), "nucleo_f411re"))["industrial"]["can"]


def _verino_has(board: str) -> bool:
    import os
    from pathlib import Path
    root = Path(os.environ.get("VERINO_DIR") or Path(__file__).parents[2] / "verino")
    return (root / "chipdata" / "boards" / f"{board}.yaml").exists()


@pytest.mark.verino
def test_bus_examples_get_their_pins_on_every_listed_board():
    from simora.app import EXAMPLE_LIST, EXAMPLES, bus_pins, wants_buses, resolve_parts, pin_id
    for ex in [e for e in EXAMPLE_LIST if e["id"] in ("can_node", "modbus_meter")]:
        app = (EXAMPLES / ex["file"]).read_text()
        for b in ex["boards"]:
            if b in ("nrf52840_dk", "mimxrt1064_evk") and not _verino_has(b):   # an older Verino; the session tests say so
                continue
            w = resolve_parts(b, ex["parts"])
            lines = bus_pins(b, {"src/app.cpp": app}, {pin_id(g["pin"]): g["name"] for g in w["gpio"] if not g.get("onboard")})
            ours = ex["id"] == "can_node" and b in ("nucleo_f767zi", "nucleo_g474re", "nucleo_h743zi")   # no CAN pins in Verino's board file
            assert lines and all(("chosen by Simora" if ours else "Verino's") in ln for ln in lines), (ex["id"], b)
            pins_h = w["pins_h"].replace("}  // namespace pins", "\n".join(lines + ["}  // namespace pins"]))
            assert set(wants_buses(b, {"src/app.cpp": app, "include/pins.h": pins_h})) == \
                {"can" if ex["id"] == "can_node" else "modbus"}, (ex["id"], b)


@pytest.mark.verino
def test_bus_pins_refuse_clashes_and_unknown_boards():
    from simora.app import bus_pins
    app = {"src/app.cpp": "vr::Can can{pins::CAN, 500000};"}
    assert bus_pins("esp32c3", {"src/app.cpp": "int x;"}, {}) == []       # nothing named
    assert "CanBus CAN{0, 4, 5}" in bus_pins("esp32c3", app, {})[0]
    with pytest.raises(ValueError, match="relay uses"):                   # twin: a part on GPIO4
        bus_pins("esp32c3", app, {4: "relay"})
    with pytest.raises(ValueError, match="the chip has no CAN controller"):   # twin
        bus_pins("blackpill", app, {})
    assert "CanBus CAN{0, " in bus_pins("esp32c6", app, {})[0]
    assert "CAN{1, 12, 11}" in bus_pins("nucleo_l432kc", app, {})[0]       # the chip's own CAN pins
    a, b = re.search(r"CAN\{0, (\d+), (\d+)\}", bus_pins("esp32c3-mini1", app, {0: "relay"})[0]).groups()
    assert a != b and "0" not in (a, b)                                    # a module: any two free pins
    modem = {"src/app.cpp": "vr::Uart uart{pins::UART_MODEM, 115200};"}   # no example names its pins there: Verino's solver picks them
    assert all("UartBus UART_MODEM{" in bus_pins(b, modem, {})[0] for b in ("nucleo_c071rb", "nucleo_l432kc", "esp32c3-mini1", "esp32s3"))
    assert "UART_MODEM{2," in bus_pins("blackpill_f401cc", modem, {})[0]   # not USART1, which carries the log there


def test_i2c_pins_block_a_bus_only_when_i2c_is_used():
    from simora.app import bus_taken, resolve_parts, DEFAULT_PARTS
    app = {"src/app.cpp": "vr::Can can{pins::CAN, 500000};"}
    assert 4 not in bus_taken("esp32c3", resolve_parts("esp32c3", []), app)            # no I2C: GPIO4 free for CAN
    assert bus_taken("esp32c3", resolve_parts("esp32c3", DEFAULT_PARTS), app)[4] == "the I2C bus"   # twin: I2C parts
    assert 4 in bus_taken("esp32c3", resolve_parts("esp32c3", []), {"src/app.cpp": "vr::I2c bus{pins::I2C_SDA};"})


@pytest.mark.verino
def test_resolve_parts_leaves_the_callers_parts_alone():
    # the example list's parts are module constants: a W5500's chip select chosen for one board must not
    # stick to the next board (the F767's PF13 reached the Blue Pill, which has no PF13)
    from simora.app import resolve_parts
    parts = [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}]
    resolve_parts("nucleo_f767zi", parts)
    assert parts == [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}]
    resolve_parts("bluepill_f103c8", parts)   # twin before the fix: "eth_cs is locked to PF13"


def test_dashboard_page_is_verinos():
    import os
    from pathlib import Path
    v = Path(os.environ.get("VERINO_DIR", "")) / "examples/web_dashboard/web/index.html"
    if not v.is_file():
        pytest.skip("VERINO_DIR not set")
    assert (Path(__file__).parents[1] / "simora/web/examples/dashboard.html").read_text() == v.read_text()


def test_press_returns_what_the_firmware_printed_while_held():
    import asyncio
    from simora.app import Bench
    b = Bench.__new__(Bench)
    b.sess = type("S", (), {"drive": lambda self, p, v: None})()
    outs = iter([["led on"], ["released"]])   # a falling-edge handler prints while the button is down

    async def wait_vt(s):
        return next(outs)
    b.wait_vt = wait_vt
    assert asyncio.run(b.tool_press("PA0")) == {"serial_next_1s": ["led on", "released"]}


def test_press_on_a_button_part_goes_through_the_part_not_a_bare_drive():
    import asyncio
    from simora.app import Bench
    did = []
    b = Bench.__new__(Bench)
    b.sess = type("S", (), {"gpio": {"away": {"name": "away", "type": "button", "pin": "PA4"}},
                            "drive": lambda self, p, v: did.append(("drive", p, v)),
                            "part": lambda self, n, v, what=None: did.append(("part", n, v))})()

    async def wait_vt(s):
        return []
    b.wait_vt = wait_vt
    asyncio.run(b.tool_press("PA4"))
    asyncio.run(b.tool_press(part="away"))
    asyncio.run(b.tool_press("PA0"))   # no part there: the pin itself
    assert did == [("part", "away", 1), ("part", "away", 0)] * 2 + [("drive", "PA0", 0), ("drive", "PA0", 1)]
    assert "no button part" in asyncio.run(b.tool_press(part="nope"))
    did.clear()   # an encoder's or joystick's switch: the part's press input (found by a Sonnet eval agent)
    b.sess = type("S", (), {"gpio": {"knob": {"name": "knob", "type": "encoder", "pin": "PB2",
                                              "pins": {"a": "PB2", "b": "PA4", "sw": "PB12"}}},
                            "part": lambda self, n, v, what=None: did.append((n, v, what))})()
    asyncio.run(b.tool_press(part="knob"))
    asyncio.run(b.tool_press("PB12"))
    assert did == [("knob", 1, "press"), ("knob", 0, "press")] * 2


@pytest.mark.verino
def test_a_motor_gets_a_pin_per_driver_input_and_one_session_part():
    from simora.app import resolve_parts, session_file
    import yaml
    w = resolve_parts("esp32c3", [{"name": "fan", "type": "motor", "params": {"driver": "l298n"}}])
    assert "FAN_IN1" in w["pins_h"] and "FAN_EN" in w["pins_h"] and "L298N EN" in w["pins_h"]
    m = [g for g in w["gpio"] if g["type"] == "motor"]
    assert len(m) == 1 and set(m[0]["pins"]) == {"in1", "in2", "en"} and m[0]["params"]["driver"] == "l298n"
    assert any("VM supply" in n for n in w["notes"])
    labels = {x["pin"] for x in w["wires"] if x["part"] == "fan"}
    assert labels == {"IN1", "IN2", "EN", "VCC", "GND"}
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        spec = yaml.safe_load(session_file("esp32c3", [], Path("fw.elf"), Path(d), gpio=w["gpio"]).read_text())
    gp = [g for g in spec["board"]["gpio_parts"] if g["type"] == "motor"]
    assert gp and gp[0]["pins"] == m[0]["pins"]


@pytest.mark.verino
def test_esp32c6_session_names_the_pads_of_each_bus(tmp_path):
    from simora.app import bus_pins, bus_taken, resolve_parts
    from simora.appsession import check_engine
    app = {"src/app.cpp": "#include <verino_modbus.h>\nvr::Uart uart{pins::UART_RS485, 9600}; pins::RS485_DE; vr::modbus::Master m{bus};"}
    w = resolve_parts("esp32c6", [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "eth", "model": "w5500"}])
    taken = bus_taken("esp32c6", w, app)
    lines = bus_pins("esp32c6", app, dict(taken))
    nums = [int(n) for n in re.findall(r"\d+", "".join(line.split("//")[0].split("{")[-1].split("=")[-1] for line in lines))]
    assert nums[0] == 1 and not set(nums[1:]) & set(taken)      # UART1, on pins nobody uses
    files = {**app, "include/pins.h": "\n".join(lines)}
    board = yaml.safe_load(session_file("esp32c6", w["bus"], tmp_path / "fw.elf", tmp_path, w["gpio"],
                                        files=files).read_text())["board"]
    pins = {g["type"]: g["pin"] for g in w["gpio"]}
    assert board["buses"] == {"i2c0": {"sda": "GPIO6", "scl": "GPIO7"},
                              "spi2": {"sck": pins["_spi_clk"], "mosi": pins["_spi_mosi"], "miso": pins["_spi_miso"]},
                              "uart1": {"tx": f"GPIO{nums[1]}", "rx": f"GPIO{nums[2]}"}}
    check_engine("esp32c6", {"src/app.cpp": "vr::net::x"}, w)   # a W5500 carries the network
    none = resolve_parts("esp32c6", [])
    for text in ("vr::net::x", "vr::ble::x"):   # the chip's own radio
        check_engine("esp32c6", {"src/app.cpp": text}, none)
    for text, parts, why in (("", [{"name": "sr", "type": "shift165"}], "faster"), ("", [{"name": "cell", "model": "hx711"}], "faster")):
        with pytest.raises(ValueError, match=why):
            check_engine("esp32c6", {"src/app.cpp": text}, resolve_parts("esp32c6", parts))
        assert resolve_parts("esp32c6", parts)["notes"][0].startswith("not simulated: ESP32-C6")   # told when the part is added, on this board only
        assert not any("not simulated" in n for n in resolve_parts("esp32c3", parts)["notes"])


def test_the_access_point_takes_the_name_the_app_gives(tmp_path):
    from simora.appsession import access_point
    from simora.app import session_file
    named = {"src/app.cpp": 'vr::net::begin({"home", "s3cret-pass"});'}
    assert access_point(named) == {"ssid": "home", "password": "s3cret-pass"}
    assert access_point({"src/app.cpp": '#define VR_WIFI_SSID "x"\n#define VR_WIFI_PASSWORD "yyyyyyyy"\n'}) == {"ssid": "x", "password": "yyyyyyyy"}
    assert access_point({"src/app.cpp": '#ifndef VR_WIFI_SSID\n#define VR_WIFI_SSID "x"\n#define VR_WIFI_PASSWORD "y"\n#endif'}) == {}   # the build's name wins
    board = yaml.safe_load(session_file("esp32c6", [], tmp_path / "fw.elf", tmp_path, [], network=True, files=named).read_text())["board"]
    assert board["network"] == "user" and board["wifi"]["ssid"] == "home"
    assert "wifi" not in yaml.safe_load(session_file("esp32c3", [], tmp_path / "fw.elf", tmp_path, [], network=True, files=named).read_text())["board"]


def test_pin_ids_of_each_chip_family():
    from simora.appparts import pin_id
    assert [pin_id(p) for p in ("GPIO7", "PC13", "P0.13", "P1.01")] == [7, 2 * 16 + 13, 13, 32 + 1]
    with pytest.raises(ValueError, match="P<port>.<n>"):
        pin_id("P2.01")


@pytest.mark.verino
def test_imxrt_session(tmp_path):
    if not _verino_has("mimxrt1064_evk"):
        pytest.skip("this Verino has no board data for the i.MX RT1064 EVK")
    from simora.app import bus_pins, bus_taken, resolve_parts
    from simora.appsession import check_engine
    from simora.check import check
    board = "mimxrt1064_evk"
    app = {"src/app.cpp": "#include <verino_modbus.h>\nvr::Uart uart{pins::UART_RS485, 9600}; pins::RS485_DE; vr::modbus::Master m{bus};"}
    w = resolve_parts(board, [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "eth", "model": "w5500"},
                              {"name": "knob", "type": "pot"}, {"name": "lamp", "type": "led", "pin": "GPIO3_IO13"}])
    pin = {g["name"]: g["pin"] for g in w["gpio"]}
    assert pin["lamp"] == "GPIO3_IO13" and pin["knob"].startswith("GPIO1_IO") and pin["user_led"] == "GPIO1_IO09"
    for line in ("LAMP = 77;", "SW8 = 128;", "I2C_SDA = 17;", "I2C_PORT = 1;", "SPI_PORT = 1;"):
        assert line in w["pins_h"]
    assert next(p for p in w["bus"] if p["name"] == "eth")["bus"] == "lpspi1"
    taken = bus_taken(board, w, app)
    assert taken[17] == "the I2C bus" and "UartBus UART_RS485{2, 18, 19}" in bus_pins(board, app, dict(taken))[0]
    (tmp_path / "fw.elf").write_bytes(b"")
    assert not check(session_file(board, w["bus"], tmp_path / "fw.elf", tmp_path, w["gpio"]))[2]
    check_engine(board, {"src/app.cpp": "vr::net::x"}, w)   # a W5500 carries the network
    for text, why in (("vr::net::x", "no Wi-Fi"), ("vr::ble::x", "BLE")):
        with pytest.raises(ValueError, match=why):
            check_engine(board, {"src/app.cpp": text}, resolve_parts(board, []))
    for bad, why in (("GPIO1_IO12", "console"), ("GPIO2_IO00", "not on the")):
        with pytest.raises(ValueError, match=why):
            resolve_parts(board, [{"name": "lamp", "type": "led", "pin": bad}])


@pytest.mark.verino
def test_nrf52840_session(tmp_path):
    if not _verino_has("nrf52840_dk"):
        pytest.skip("this Verino has no board data for the nRF52840 DK (its branch claude/nrf52840-backend)")
    from simora.app import bus_pins, bus_taken, resolve_parts
    from simora.appsession import check_engine
    from simora.check import check
    app = {"src/app.cpp": "#include <verino_modbus.h>\nvr::Uart uart{pins::UART_RS485, 9600}; pins::RS485_DE; vr::modbus::Master m{bus};"}
    w = resolve_parts("nrf52840_dk", [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "eth", "model": "w5500"},
                                      {"name": "knob", "type": "pot"}, {"name": "lamp", "type": "led", "pin": "P1.01"}])
    pin = {g["name"]: g["pin"] for g in w["gpio"]}
    assert pin["lamp"] == "P1.01" and pin["knob"].startswith("P0.") and pin["led1"] == "P0.13"
    assert "constexpr vr::PinId LAMP = 33;" in w["pins_h"] and "I2C_SDA = 26;" in w["pins_h"] and "SPI_PORT = 2;" in w["pins_h"]
    taken = bus_taken("nrf52840_dk", w, app)
    lines = bus_pins("nrf52840_dk", app, dict(taken))
    nums = [int(n) for n in re.findall(r"\d+", "".join(line.split("//")[0].split("{")[-1].split("=")[-1] for line in lines))]
    assert nums[0] == 1 and not set(nums[1:]) & set(taken)      # UARTE1, on pins nobody uses
    (tmp_path / "fw.elf").write_bytes(b"")
    f = session_file("nrf52840_dk", w["bus"], tmp_path / "fw.elf", tmp_path, w["gpio"])
    assert not check(f)[2]
    check_engine("nrf52840_dk", {"src/app.cpp": "vr::net::x"}, w)   # a W5500 carries the network
    none = resolve_parts("nrf52840_dk", [])
    for text, why in (("vr::net::x", "no Wi-Fi"), ("vr::ble::x", "BLE")):
        with pytest.raises(ValueError, match=why):
            check_engine("nrf52840_dk", {"src/app.cpp": text}, none)
    check_engine("nrf52840_dk", {"src/app.cpp": "vr::Counter c{4}; vr::AnalogStream s{3, 1000};"}, none)
    with pytest.raises(ValueError, match="console"):
        resolve_parts("nrf52840_dk", [{"name": "lamp", "type": "led", "pin": "P0.06"}])


@pytest.mark.verino
def test_numaker_session(tmp_path):
    from simora.app import resolve_parts
    from simora.appsession import check_engine
    from simora.check import check
    b = "numaker_m032se"
    w = resolve_parts(b, [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "eth", "model": "w5500"},
                          {"name": "knob", "type": "pot"}, {"name": "lamp", "type": "led", "pin": "PB3"}])
    pin = {g["name"]: g["pin"] for g in w["gpio"]}
    assert pin["lamp"] == "PB3" and re.fullmatch(r"PB\d+", pin["knob"])       # the ADC is on port B
    assert "constexpr vr::PinId LAMP = 19;" in w["pins_h"] and "I2C_SDA = 32;" in w["pins_h"] and "SPI_PORT = 0;" in w["pins_h"]
    (tmp_path / "fw.elf").write_bytes(b"")
    assert not check(session_file(b, w["bus"], tmp_path / "fw.elf", tmp_path, w["gpio"]))[2]
    check_engine(b, {"src/app.cpp": "vr::net::x"}, w)   # a W5500 carries the network
    none = resolve_parts(b, [])
    for text, why in (("vr::net::x", "no Wi-Fi"), ("vr::ble::x", "BLE")):
        with pytest.raises(ValueError, match=why):
            check_engine(b, {"src/app.cpp": text}, none)
    check_engine(b, {"src/app.cpp": "vr::Counter c{4}; vr::AnalogStream s{3, 1000};"}, none)


@pytest.mark.verino
def test_zero_session(tmp_path):
    from simora.app import resolve_parts
    from simora.appsession import bus_pins, check_engine, direction_pin, wants_buses
    from simora.check import check
    b = "zero"
    w = resolve_parts(b, [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "eth", "model": "w5500"},
                          {"name": "knob", "type": "pot"}, {"name": "lamp", "type": "led", "pin": "PB9"}])
    assert "constexpr vr::PinId LAMP = 41;" in w["pins_h"] and "I2C_SDA = 22;" in w["pins_h"]   # port * 32 + pin
    assert "I2C_PORT = 3;" in w["pins_h"] and "SPI_PORT = 4;" in w["pins_h"]                      # SERCOM3, SERCOM4
    assert next(g["pin"] for g in w["gpio"] if g["name"] == "knob") in ("PA2", "PB8", "PA4", "PA5", "PB2")   # A0..A5 but the lamp's
    (tmp_path / "fw.elf").write_bytes(b"")
    assert not check(session_file(b, w["bus"], tmp_path / "fw.elf", tmp_path, w["gpio"]))[2]
    check_engine(b, {"src/app.cpp": "vr::net::x"}, w)
    with pytest.raises(ValueError, match="no Wi-Fi"):
        check_engine(b, {"src/app.cpp": "vr::net::x"}, resolve_parts(b, []))
    app = {"src/app.cpp": "vr::Uart uart{pins::UART_RS485, 9600}; vr::Rs485 bus{uart, pins::RS485_DE}; vr::modbus::Master m{bus};"}
    header = "\n".join(bus_pins(b, app, {}))
    got = wants_buses(b, app | {"include/pins.h": header})["modbus"]
    de = int(re.search(r"RS485_DE = (\d+)", header)[1])
    assert (got["uart"], got["baud"], got["de"]) == ("sercom0", 9600, f"P{chr(65 + de // 32)}{de % 32}")   # the console is sercom5
    assert direction_pin({"engine": "renode", "platform": "stm32:STM32F411CE"}, {"src/app.cpp": "vr::Rs485 bus{uart, 41};"}) == "PC9"


def test_esp32c6_without_the_emulator_says_so_before_a_build(tmp_path, monkeypatch):
    import asyncio

    from simora.bench import Bench
    monkeypatch.delenv("ESP_EMU", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))          # not installed
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    r = asyncio.run(Bench(tmp_path, None, lambda m: None).build_run("esp32c6", {"src/app.cpp": "x"}, []))
    assert not r["ok"] and "simora setup --esp-emu" in r["error"]


def test_every_starter_and_example_has_something_to_try():
    """The page knows a project by its first line; the effects are checked by checks/web_page.py hints."""
    import re
    from simora.app import catalog
    c = catalog()
    first = {}
    for p in [{"id": b["id"], "app": b["template"], "try": b["try"]} for b in c["boards"]] + c["examples"]:
        line = p["app"].lstrip().split("\n", 1)[0]
        assert first.setdefault(line, p["try"]) == p["try"], f"{p['id']}: a project with other hints starts with the same line"
        assert p["try"], p["id"]
        for h in p["try"]:
            assert len(h["text"]) < 130 and h["text"].endswith((".", "mV.")) and h["do"], h
            (kind, rx), = ((k, v) for k, v in h["see"].items() if k != "within")
            assert kind in ("serial", "event", "page") and re.compile(rx)


def test_a_wait_in_board_time_outlasts_a_slow_computer_but_not_a_stopped_clock():
    import asyncio
    import threading
    import time
    from types import SimpleNamespace
    from simora.app import Bench
    run, stop = SimpleNamespace(vt=0.0, uart=[]), threading.Event()

    def slow():   # stands still for a while (models compile), then runs, then stops for good
        time.sleep(0.4)
        while run.vt < 0.5 and not stop.is_set():
            run.vt = round(run.vt + 0.1, 3)
            time.sleep(0.05)
        stop.wait(10)
    b = object.__new__(Bench)
    b.sess, b.thread, b.STALL_LIMIT_S, b.START_LIMIT_S = SimpleNamespace(run=run), threading.Thread(target=slow, daemon=True), 0.3, 5.0
    b.thread.start()
    asyncio.run(b.wait_vt(0.4))
    assert run.vt >= 0.4
    t0 = time.monotonic()
    asyncio.run(b.wait_vt(1.0))   # never reached
    stop.set()
    assert run.vt < 1.0 and time.monotonic() - t0 < 5


def test_what_the_simulator_would_leave_silent_is_refused_before_the_build():
    from simora.appsession import check_engine
    from simora.app import resolve_parts
    for board, other, app in (("nrf52840_dk", "esp32", "vr::ble::begin();"),):
        with pytest.raises(ValueError, match="not simulated on this board"):
            check_engine(board, {"src/app.cpp": app}, resolve_parts(board, []))
        check_engine(other, {"src/app.cpp": app}, resolve_parts(other, []))
    for board, app in (("xiao_esp32s3", "vr::sleep::light(500);"), ("esp32", "vr::AnalogStream s{pins::POT, vr::khz(20)};")):   # refused until patch 0014
        check_engine(board, {"src/app.cpp": app}, resolve_parts(board, []))


def test_each_pin_reaches_a_timer_channel_by_its_own_number():
    from simora.engines.renode import timer_pins
    repl = "timer2: Timers.SimoraStm32Timer @ sysbus 0x40000000\ntimer9: Timers.STM32_Timer @ sysbus 0x40014000\ngpioPortA:\n    0 -> timer2@00 | exti@0\n    5 -> timer2@0\ngpioPortB:\n    3 -> timer2@01 | timer9@01\n"
    out = timer_pins(repl)
    assert "0 -> timer2@1000 | exti@0" in out and "5 -> timer2@1005" in out and "3 -> timer2@2019 | timer9@01" in out


@pytest.mark.verino
def test_a_fan_and_an_encoder_get_pins_that_count_in_hardware():
    from simora.app import resolve_parts
    from simora.hwcatalog import _pins_module
    mod = _pins_module()
    for board in ("blackpill", "bluepill_f103c8", "esp32"):
        r = resolve_parts(board, [{"name": "fan", "type": "fan4"}, {"name": "knob", "type": "encoder"}])
        got = {p["name"]: p["pins"] for p in r["gpio"] if "pins" in p}
        b = mod.load_board(BOARDS[board]["verino"])
        roles = {"tach": ("fan", "counter", "fan"), "a": ("knob", "encoder_a", "knob"), "b": ("knob", "encoder_b", "knob")}
        mod.solve(b, [{"name": k, "role": role, "bus": bus, "gpio": int(got[part][k][4:]) if board == "esp32" else got[part][k]}   # raises if one cannot count
                      for k, (part, role, bus) in roles.items()], wifi=False)
        assert not any("no hardware counter" in n for n in r["notes"])
    r = resolve_parts("esp32c3", [{"name": "fan", "type": "fan4"}])   # the C3 counts by interrupts (Verino's soft_counter.h): any pin, nothing to say
    assert "tach" in next(p for p in r["gpio"] if p["name"] == "fan")["pins"] and not any("no hardware counter" in n for n in r["notes"])


def test_the_shown_board_is_built_ahead():
    """The newest board that stays on the page, once; boards passed on the way are left out."""
    import time
    from simora.app import Warmer
    built = []
    w = Warmer(None, build=built.append, settle=0.3)

    def wait(n):
        end = time.monotonic() + 10
        while len(built) < n and time.monotonic() < end:
            time.sleep(0.01)
    for b in ("esp32", "blackpill", "esp32c3"):
        w.want(b)
    wait(1)
    w.want("blackpill")
    wait(2)
    w.want("esp32c3")
    time.sleep(0.8)
    assert built == ["esp32c3", "blackpill"]


def test_a_page_waits_for_the_place_of_one_that_just_closed(tmp_path, monkeypatch):
    """A closed page holds its place until its engine has stopped. One that comes meanwhile waits; one that finds all places in use is refused at once."""
    import asyncio
    import json
    import time

    from simora import app
    from simora.serve import Limits

    class Socket:
        def __init__(self):
            self.sent, self.gone = [], asyncio.Event()

        async def send(self, text):
            self.sent.append(json.loads(text))

        def __aiter__(self):
            return self

        async def __anext__(self):
            await self.gone.wait()
            raise StopAsyncIteration

    async def slow(self):
        await asyncio.sleep(0.5)
    monkeypatch.setattr(app.Bench, "stop_session", slow)

    async def go():
        limits = Limits(max_sessions=1)
        page = lambda ws: asyncio.create_task(app._workbench(ws, tmp_path, None, limits, [0]))
        first, second, third = Socket(), Socket(), Socket()
        a = page(first)
        await asyncio.sleep(0.2)
        await page(second)
        assert second.sent[0]["reason"] == "busy"            # the first is still open
        first.gone.set()
        await asyncio.sleep(0.1)
        t0, c = time.monotonic(), page(third)
        await a
        await asyncio.sleep(0.3)
        assert third.sent and third.sent[0].get("t") != "end" and time.monotonic() - t0 < 5
        third.gone.set()
        await c
        assert limits.active == limits.closing == 0
    asyncio.run(go())
