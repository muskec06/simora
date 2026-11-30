"""Workbench (S3-05): what the client may send, and the session file built from it."""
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


def test_session_file_puts_parts_on_the_board_bus(tmp_path):
    spec = yaml.safe_load(session_file("blackpill", [{"name": "env", "model": "bme280", "address": 0x76}],
                                       tmp_path / "fw.elf", tmp_path).read_text())
    assert spec["live"] is True and spec["board"]["platform"] == "stm32:STM32F411CE"
    assert spec["board"]["parts"][0]["bus"] == "i2c1"


def test_renode_boards_set_the_core_clock():
    # without systick_hz Renode's SysTick runs at 72 MHz: a 100 MHz F411 then keeps time 1.39x slow
    assert all(b["board"].get("systick_hz") for b in BOARDS.values() if b["board"]["engine"] == "renode")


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
