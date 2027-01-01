# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora init` (phase 31/03) without an engine: the chip, the project's files, the line that is the app's own. With engines: checks/init_projects.py."""
import json
import re
import struct

import pytest
import yaml

from simora import init
from simora.check import check
from simora.engines.qemu import flash_size, idf_files
from simora.engines.renode import _links, by_links, link_folder


def elf(path, machine=40):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HH", 2, machine) + bytes(32))
    return path


@pytest.mark.parametrize("mcu, key", [("stm32f411ceu6", "stm32:STM32F411CE"), ("STM32H743ZITx", "simora:stm32h743.repl"), ("nrf52840", "platforms/cpus/nrf52840.repl"),
                                      ("STM32F103C8T6", "stm32:STM32F103C8"), ("mimxrt1064dvl6a", "platforms/boards/mimxrt1064_evk.repl")])
def test_chip_by_any_of_its_names(mcu, key):
    assert init.board_of(mcu) == {"engine": "renode", "platform": key}


def test_esp_chips_go_to_their_engine():
    assert [init.board_of(c)["engine"] for c in ("esp32", "ESP32-S3", "esp32c3", "esp32c5", "esp32c6")] == ["qemu"] * 3 + ["esp-emu"] * 2


@pytest.mark.parametrize("mcu, near", [("stm32f407vgt6", "STM32F405RG"), ("stm32f411rct6", "STM32F411RE"), ("stm32g431kbt6", "STM32G474RE"), ("stm32h750vbt6", "STM32H743ZI"), ("esp32s2", "esp32s3"),
                                       ("esp32h2", "esp32c6"), ("nrf52832", "nRF52840"), ("mimxrt1062", "MIMXRT1064"), ("stm32u575zi", ""), ("rp2040", ""), ("atmega328p", "")])
def test_a_chip_that_simora_lacks_gets_the_nearest(mcu, near):
    assert init.board_of(mcu) == {}
    assert init.nearest(mcu) == near
    assert not near or init.board_of(near)
    with pytest.raises(init.Stop, match=f"--board {near}" if near else "none like it"):
        init.chip_board(mcu, "board x")


def test_every_chip_named_to_the_user_is_one():
    assert all(init.board_of(c) for c in init.known())


ESP_IDF = ["ESP-ROM:esp32c3-api1-20210207", "rst:0x1 (POWERON),boot:0xc", "entry 0x403cc710", "\x1b[0;32mI (24) boot: ESP-IDF 6.1.1 2nd stage bootloader\x1b[0m", "I (80) cpu_start: Pro cpu start",
           "W (90) some_part: a word before the app", "I (100) main_task: Started on CPU0", "I (110) main_task: Calling app_main()", "\x1b[0;32mI (120) own: START 1\x1b[0m"]


def test_the_app_begins_where_esp_idf_says_so():
    assert init.own_lines(ESP_IDF) == (8, 7)
    assert init.own_lines(ESP_IDF[:7]) == (None, None)   # not there yet: nothing to choose
    assert init.pattern(ESP_IDF[8]) == r"own: START 1\b"   # no time, no colours


def test_an_app_that_prints_nothing_leaves_the_systems_line():
    app, system = init.own_lines([*ESP_IDF[:5], *ESP_IDF[6:8]], last=True)
    assert app is None and system == 6


@pytest.mark.parametrize("lines, first", [(["ets Jul 29 2019 12:21:46", "", "load:0x40078000,len:16612", "ho 0 tail 12 room 4", "entry 0x400805b4", "Hello 1"], 5), (["*** Booting Zephyr OS build v4.1 ***", "[00:00:00.010,000] <inf> main: up"], 1),
                                          (["\ufffd\ufffd~x", "-----", "ready"], 2), (["I (90) BLE_INIT: BT controller compile version [51d9dfd]", "I (95) wifi:Init data frame", "I (99) app: up"], 2), (["E (12) pmu_init: blk_version is less than 2", "START 1"], 1)])
def test_lines_of_the_rom_and_noise_are_passed_over(lines, first):
    assert init.own_lines(lines)[0] == first


@pytest.mark.parametrize("line", ["T = 23.5 C (ok) [1/2] it's #1 & on", "a: b", "100 %", "x{2} \\ y|z ^$"])
def test_the_pattern_finds_its_line_and_yaml_keeps_it(line, tmp_path):
    p = init.pattern(line)
    assert re.search(p, f"I (77) {line}")
    f = elf(tmp_path / "a.elf").with_suffix(".yaml")
    f.write_text(init.scenario_text({}, {"name": "a", "engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1"}, "a.elf", f"  - expect: {{uart: {init.quoted(p)}, within: 1s}}\n", "# x\n"))
    sc, _, problems = check(f)
    assert problems == [] and sc["steps"][0]["expect"]["uart"] == p


def test_cubemx_folder(tmp_path):
    (tmp_path / "app.ioc").write_text("Mcu.CPN=STM32F411CEU6\nMcu.IP0=NVIC\nMcu.IP4=USART2\nRCC.HSE_VALUE=16000000\n")
    with pytest.raises(init.Stop, match="build the project first"):
        init.find(tmp_path, None, None, print)
    e = elf(tmp_path / "build" / "Debug" / "app.elf")
    p = init.find(tmp_path, None, None, print)
    assert (p["mcu"], p["elf"], p["hse"], p["uarts"]) == ("STM32F411CEU6", e, 16_000_000, ["usart2"])
    assert init.find(e, None, None, print)["root"] == tmp_path   # from the ELF file itself, too


def idf_project(root):
    (root / "build" / "bootloader").mkdir(parents=True)
    (root / "CMakeLists.txt").write_text("include($ENV{IDF_PATH}/tools/cmake/project.cmake)\n")
    (root / "sdkconfig").write_text("CONFIG_SPIRAM=y\nCONFIG_SPIRAM_MODE_OCT=y\n")
    return root / "build"


def test_esp_idf_folder(tmp_path):
    build = idf_project(tmp_path)
    with pytest.raises(init.Stop, match="idf.py build"):
        init.find(tmp_path, None, None, print)
    (build / "project_description.json").write_text(json.dumps({"project_name": "hello", "target": "esp32s3", "app_elf": "hello.elf"}))
    e = elf(build / "hello.elf", 94)
    for given in (tmp_path, e):
        p = init.find(given, None, None, print)
        assert (p["root"], p["mcu"], p["elf"], p["psram"]) == (tmp_path, "esp32s3", e, "oct")


def test_flash_of_an_idf_build(tmp_path):
    build = idf_project(tmp_path)
    (build / "flasher_args.json").write_text(json.dumps({"flash_files": {"0x0": "bootloader/bootloader.bin", "0x8000": "t.bin", "0x20000": "hello.bin"}, "bootloader": {"file": "bootloader/bootloader.bin"}}))
    (build / "bootloader" / "bootloader.bin").write_bytes(bytes([0xE9, 3, 2, 4 << 4 | 0xF]))
    assert [o for o, _ in idf_files(build)["parts"]] == ["0x0", "0x8000", "0x20000"]
    assert flash_size(build, "esp32s3") == "16MB"
    (build / "bootloader.bin").write_bytes(b"test")   # PlatformIO's folder: its own names win
    assert idf_files(build) == {}


def test_an_elf_file_alone_needs_its_chip(tmp_path):
    e = elf(tmp_path / "proj" / "build" / "x.elf")
    with pytest.raises(init.Stop, match="--board"):
        init.find(e, None, None, print)
    assert init.find(e, None, "STM32F411CE", print)["root"] == tmp_path / "proj"
    with pytest.raises(init.Stop, match="is for Arm, the chip is RISC-V"):
        init._arch(e, init.board_of("esp32c3"))


def test_no_file_is_overwritten(tmp_path, capsys):
    e = elf(tmp_path / "x.elf")
    (tmp_path / "sim").mkdir()
    twin = tmp_path / "sim" / "scenario-fail.yaml"
    twin.write_text("mine\n")
    assert init.main(e, None, "STM32F411CE") == 2
    assert "is there already" in capsys.readouterr().err and twin.read_text() == "mine\n" and not (tmp_path / "sim" / "scenario.yaml").exists()


def test_crystal_from_the_build_flags():
    assert init._hse("-DHSE_VALUE=25000000 -DX") == init._hse("-D HSE_VALUE=((uint32_t)25000000U)") == 25_000_000
    assert init._hse("-DOTHER=1") is None


def test_renode_gets_folders_with_spaces_by_a_link(tmp_path):
    d = tmp_path / "their project"
    d.mkdir()
    (d / "a.log").write_text("x")
    link_folder(d)
    line = by_links(f"logFile @{d}/a.log true")
    assert " " not in line[len("logFile @"):-len(" true")]
    assert open(line.split("@")[1].split()[0]).read() == "x"
    link_folder(tmp_path)
    assert str(tmp_path) not in _links   # no space, no link


def test_a_crash_of_platformio_is_told_by_its_own_line():
    crash = "Traceback (most recent call last):\n  File x\nFileExistsError: [Errno 17] File exists: '/x'\n\n" + "=" * 60 + "\nAn unexpected error occurred. Further steps:\n* Verify\n" + "=" * 60 + "\n"
    assert init._pio_error(crash) == "FileExistsError: [Errno 17] File exists: '/x'"
    assert init._pio_error("Error: no such option\n") == "Error: no such option"


def test_an_address_that_nobody_answered_becomes_a_line_for_the_scenario(tmp_path):
    f = elf(tmp_path / "a.elf")
    f.write_bytes(f.read_bytes() + b"MPU6500 \0")
    say, text = init.missing({"i2c1": [0x68, 0x50, 0x0B]}, f)
    assert say[0].startswith("the firmware asked 0x68 on i2c1 and nobody answered; Simora's parts with this address: mpu6500, ")   # its name is in the firmware
    assert say[2].endswith("no part of Simora has this address")
    line = next(x[4:] for x in text.splitlines() if x.startswith("#   parts: "))
    assert [(p["model"], p["bus"], p["address"]) for p in yaml.safe_load(line)["parts"]] == [("mpu6500", "i2c1", 0x68), ("eeprom_24lc256", "i2c1", 0x50)]
    assert init.missing({}, f) == ([], "")


def test_a_unit_that_asked_is_no_software_bus(tmp_path):
    """ESP-IDF's i2c_basic without its sensor restarts about every 0.13 s; the look at its pins can miss the unit that is set up for a moment."""
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"MPU9250")
    seen = {"pins": {"GPIO4": "input, pull-up", "GPIO5": "input, pull-up"}, "buses": {}}
    _, text = init.wired(seen, {}, {"i2c0": [0x68]}, elf)
    assert text.count("parts:") == 1 and "model: mpu9250, bus: i2c0, address: 0x68" in text and "by hand" not in text
    _, text = init.wired(seen, {}, {}, elf)   # nothing was asked: it may be a software bus
    assert "bus: i2c, address: 0x76, pins: {sda: GPIO4, scl: GPIO5}" in text


def test_a_bus_scan_is_no_list_of_parts(tmp_path):
    say, text = init.missing({"i2c0": list(range(8, 120))}, elf(tmp_path / "a.elf"))
    assert len(say) == 1 and "112 addresses" in say[0] and "parts:" not in text


class Seen:
    vt = 3.0

    def __init__(self, *lines, **engine):
        self.uart = [(0.1, x) for x in lines]
        self.engine = type("E", (), {k: lambda self, v=v: v for k, v in engine.items()})()


def test_what_stopped_the_firmware():
    assert init.stopped(Seen("rst:0x1 (POWERON)", "hello"), []) == []
    why, again = init.stopped(Seen("rst:0x1 (POWERON)", "hello", "\x1b[0mESP_ERROR_CHECK failed: esp_err_t 0x108", "rst:0x3 (SW)", "hello"), [])
    assert why == "the firmware stopped itself: ESP_ERROR_CHECK failed: esp_err_t 0x108" and "1 time in 3 s" in again
    assert init.stopped(Seen("hello", resets=0, standstill="Error_Handler"), []) == ["the firmware stands still in Error_Handler, an endless loop that it does not leave"]
    assert init.stopped(Seen(resets=0, standstill=""), ["HardFault at 0x8000100"]) == ["the firmware stopped itself: HardFault at 0x8000100"]


def test_a_console_on_the_usb_unit_is_found_when_uart0_is_silent(tmp_path, monkeypatch):
    asked = []

    def run(p, board, work, scan=None):
        asked.append(board.get("uart"))
        if board.get("uart") == "usb":
            return {"line": "start", "at_s": 0.1, "uart": "", "system": False}
        if p["rom"]:
            return {"line": "ESP-ROM:esp32c3", "at_s": 0.0, "uart": "", "system": True}
        raise init.Stop("nothing")
    monkeypatch.setattr(init, "_listen", run)
    for rom in (True, False):
        assert init.listen({"rom": rom}, {"engine": "qemu", "machine": "esp32c3"}, tmp_path)["uart"] == "usb"
    assert init.listen({"rom": True}, {"engine": "qemu", "machine": "esp32"}, tmp_path)["system"]   # the ESP32 has no such unit
    assert asked == [None, "usb", None, "usb", None]
