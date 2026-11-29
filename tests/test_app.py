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
