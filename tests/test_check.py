# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Scenario check: every kind of mistake is reported once, with its place and what to change."""
import copy
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.check import check, schema_problems  # noqa: E402
from simora.runner import run  # noqa: E402

GOOD = {
    "board": {"name": "bp", "engine": "renode", "platform": "platforms/cpus/stm32f4.repl", "uart": "usart1",
              "parts": [{"name": "bme280", "model": "bme280", "bus": "i2c1", "address": 0x76}]},
    "firmware": "fw.elf",
    "timeout": "8s",
    "steps": [
        {"expect": {"uart": r"T=25\.08", "within": "2s"}},
        {"at": "2s", "set": {"bme280": {"temperature_c": 31.5}}},
        {"expect": {"i2c": {"device": "bme280", "write": [0xF4, 0x27]}}},
    ],
}


def problems_for(tmp_path, mutate=None, firmware=True):
    sc = copy.deepcopy(GOOD)
    if mutate:
        mutate(sc)
    if firmware:
        (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump(sc))
    return check(f)[2]


def test_good_scenario_has_no_problems(tmp_path):
    assert problems_for(tmp_path) == []


@pytest.mark.parametrize("mutate,expected", [
    (lambda s: s["steps"][0].update(expct={}), "steps[0]: unknown key ('expct' was unexpected)"),
    (lambda s: s["steps"][1].update(at="2 seconds"), "steps[1].at: '2 seconds' does not match"),
    (lambda s: s["board"].pop("uart"), "board: 'uart' is a required property"),
    (lambda s: s["board"]["parts"][0].update(address=0x80), "board.parts[0].address: 128 is greater than the maximum of 119"),
    (lambda s: s["board"]["parts"][0].update(bus="uart1"), "board.parts[0].bus: 'uart1' does not match"),
    (lambda s: s["steps"][2]["expect"]["i2c"].update(write=[300]), "steps[2].expect.i2c.write[0]: 300 is greater than the maximum of 255"),
])
def test_schema_problems_name_the_place(tmp_path, mutate, expected):
    ps = problems_for(tmp_path, mutate)
    assert len(ps) == 1 and ps[0].startswith(expected), ps


@pytest.mark.parametrize("mutate,expected", [
    (lambda s: s["steps"][1]["set"].update(bmp180={"temperature_c": 1}),
     "steps[1].set.bmp180: no part 'bmp180' on the board (parts: bme280)"),
    (lambda s: s["steps"][1]["set"]["bme280"].update(temperature_c=120),
     "steps[1].set.bme280.temperature_c: 120 is outside -40..85 C"),
    (lambda s: s["steps"][1]["set"]["bme280"].update(altitude_m=3),
     "steps[1].set.bme280.altitude_m: bme280 has no input 'altitude_m' (inputs: temperature_c, pressure_pa, humidity_pct)"),
    (lambda s: s["steps"][0]["expect"].update(uart="T=(25"),
     "steps[0].expect.uart: not a valid regular expression"),
    (lambda s: s["steps"].append({"at": "1s", "set": {"bme280": {"humidity_pct": 50}}}),
     "steps[3].at: 1s is earlier than a previous step (2 s); steps run in order"),
    (lambda s: s["board"]["parts"][0].update(model="bme999"), "board.parts[0].model: no model 'bme999'; names like it: bme280"),
    (lambda s: s["steps"][2]["expect"]["i2c"].update(device="oled"),
     "steps[2].expect.i2c.device: no part 'oled' on the board (parts: bme280)"),
    (lambda s: s.update(timeout="1s"), "timeout: 1s ends before the last step's at (2 s)"),
    (lambda s: s["board"]["parts"][0].update(set={"humidity_pct": 101}), "board.parts[0].set.humidity_pct: 101 is outside 0..100 %"),
])
def test_semantic_problems(tmp_path, mutate, expected):
    ps = problems_for(tmp_path, mutate)
    assert len(ps) == 1 and ps[0].startswith(expected), ps


SPI_PART = {"name": "adc", "model": "mcp3008", "bus": "spi1", "cs": "PB0"}


@pytest.mark.parametrize("part,expected", [
    ({**SPI_PART, "cs": "PC16"}, "board.parts[1].cs: 'PC16' is not a pin of a renode board (PA0..PH15, SAM D21 to PB31, GPIO1_IO00..GPIO5_IO31, P0.00..P1.15)"),
    ({k: v for k, v in SPI_PART.items() if k != "cs"}, "board.parts[1]: an SPI part needs cs"),
    ({**SPI_PART, "address": 0x10}, "board.parts[1].address: SPI parts are selected by cs"),
    ({**SPI_PART, "bus": "i2c1", "address": 0x48}, "board.parts[1].bus: model mcp3008 has no I2C interface (it has: spi)"),
    ({"name": "env", "model": "bme280", "bus": "i2c1", "cs": "PA4"}, "board.parts[1]: an I2C part needs address"),
])
def test_spi_wiring_problems(tmp_path, part, expected):
    ps = problems_for(tmp_path, lambda s: s["board"]["parts"].append(part))
    assert ps and ps[0].startswith(expected), ps


def test_spi_expectation_needs_spi_part(tmp_path):
    def mutate(s):
        s["board"]["parts"].append(SPI_PART)
        s["steps"].append({"expect": {"spi": {"device": "bme280", "write": [1]}}})
    assert problems_for(tmp_path, mutate) == [
        "steps[3].expect.spi.device: 'bme280' is not on an SPI bus (SPI parts: adc)"]
    ok = lambda s: (s["board"]["parts"].append(SPI_PART), s["steps"].append({"expect": {"spi": {"device": "adc", "write": [1]}}}))
    assert problems_for(tmp_path, ok) == []


def test_qemu_spi_bus_names(tmp_path):
    def mutate(s):
        s["board"] = {"engine": "qemu", "parts": [{"name": "adc", "model": "mcp3008", "bus": "spi1", "cs": "GPIO5"}]}
        s["steps"] = s["steps"][:1]
    assert problems_for(tmp_path, mutate) == [
        "board.parts[0].bus: spi1 is not a SPI bus of the qemu board (use spi2 or spi3)"]


def _accel_board(s, line="int1", pin="PA3"):
    s["board"]["parts"].append({"name": "accel", "model": "lis3dh", "bus": "i2c1", "address": 0x18,
                                "lines": {line: pin}})


@pytest.mark.parametrize("line,pin,expected", [
    ("int2", "PA3", "board.parts[1].lines.int2: lis3dh has no line 'int2' (lines: int1)"),
    ("int1", "GPIO4", "board.parts[1].lines.int1: 'GPIO4' is not a pin of a renode board (PA0..PH15, SAM D21 to PB31, GPIO1_IO00..GPIO5_IO31, P0.00..P1.15)"),
])
def test_line_wiring_problems(tmp_path, line, pin, expected):
    ps = problems_for(tmp_path, lambda s: _accel_board(s, line, pin))
    assert ps and ps[0].startswith(expected), ps


def test_line_wiring_ok(tmp_path):
    assert problems_for(tmp_path, _accel_board) == []


def test_display_expectation_checks(tmp_path):
    def add(expect):
        def mutate(s):
            s["board"]["parts"].append({"name": "oled", "model": "ssd1306", "bus": "i2c1", "address": 0x3C})
            s["steps"].append({"expect": {"display": expect}})
        return mutate
    assert problems_for(tmp_path, add({"device": "oled", "lit": {"min": 1}})) == []
    assert problems_for(tmp_path, add({"device": "bme280", "powered": True})) == [
        "steps[3].expect.display.device: 'bme280' is not a display part (display parts: oled)"]
    assert problems_for(tmp_path, add({"device": "oled"})) == [
        "steps[3].expect.display: say what to check: powered, lit {min, max}, sha256, text or backlight"]
    assert problems_for(tmp_path, add({"device": "oled", "text": "x"})) == [
        "steps[3].expect.display.text: 'oled' is not a character display"]


def test_missing_firmware(tmp_path):
    assert problems_for(tmp_path, firmware=False) == ["firmware: fw.elf not found (build it first)"]


def test_qemu_board_rejects_renode_keys():
    board = {"engine": "qemu", "platform": "x.repl"}
    assert schema_problems(board, "board") != []
    assert schema_problems({"engine": "qemu", "machine": "esp32", "icount": 3}, "board") == []


def test_error_report_written_and_valid(tmp_path):
    sc = copy.deepcopy(GOOD)
    sc["steps"][0]["expct"] = {}
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump(sc))
    (tmp_path / "fw.elf").write_bytes(b"\x7fELF")
    rep = run(f, tmp_path / "out", exe="/nonexistent")
    assert rep["result"] == "error" and rep["problems"][0].startswith("steps[0]: unknown key")
    on_disk = json.loads((tmp_path / "out" / "report.json").read_text())
    assert schema_problems(on_disk, "report") == []


def test_full_report_shape_is_valid():
    rep = {"simora": "0.0.1", "format": 1, "scenario": "s.yaml", "result": "fail", "engine": "renode",
           "board": "bp", "time_virtual_s": 3.0, "time_wall_s": 9.5, "models": {"bme280": "0.1.0"},
           "uart_tail": ["T=31.50"],
           "steps": [{"n": 1, "step": "uart /x/", "result": "pass", "at_s": 0.7, "line": "x"},
                     {"n": 2, "step": "uart /y/", "result": "fail", "at_s": 3.0, "seen": ["x"], "hint": "h"},
                     {"n": 3, "step": "i2c", "result": "skipped"}]}
    assert schema_problems(rep, "report") == []
    rep["result"] = "maybe"
    assert schema_problems(rep, "report") == ["result: 'maybe' is not one of ['pass', 'fail', 'error']"]


QEMU_NET = {"engine": "qemu", "machine": "esp32", "network": "user"}


def test_services_need_a_network_board(tmp_path):
    ps = problems_for(tmp_path, lambda s: s.update(services={"http": {"routes": [{"path": "/x"}]}}))
    assert ps == ["services: need an ESP32 board with network: user (the device reaches them over the emulator's NAT) "
                  "or an Ethernet part (model w5500)"]


def test_an_ethernet_part_carries_services_and_link(tmp_path):
    def mutate(s):
        s["board"]["parts"] = s["board"].get("parts", []) + [{"name": "eth", "model": "w5500", "bus": "spi1", "cs": "PA4"}]
        s["services"] = {"http": {"routes": [{"path": "/x"}]}}
        s["steps"].append({"at": "3s", "link": "down"})
    assert [p for p in problems_for(tmp_path, mutate) if "service" in p or "link" in p] == []


@pytest.mark.parametrize("step,expected", [
    ({"expect": {"http": {"path": "/x"}}}, "steps[0].expect.http: the scenario has no http service (add services.http)"),
    ({"expect": {"mqtt": {"topic": "t"}}}, "steps[0].expect.mqtt: the scenario has no mqtt service (add services.mqtt)"),
    ({"send": {"mqtt": {"topic": "t", "payload": "1"}}}, "steps[0].send.mqtt: the scenario has no mqtt service (add services.mqtt)"),
])
def test_network_steps_need_their_service(tmp_path, step, expected):
    def mutate(s):
        s["board"] = dict(QEMU_NET)
        s["steps"] = [step]
    assert problems_for(tmp_path, mutate) == [expected]


def test_network_scenario_is_valid(tmp_path):
    def mutate(s):
        s["board"] = dict(QEMU_NET)
        s["services"] = {"http": {"routes": [{"method": "POST", "path": "/data", "status": 201}]}, "mqtt": {}}
        s["steps"] = [{"expect": {"http": {"method": "POST", "path": "^/data", "body": "t="}, "within": "5s"}},
                      {"send": {"mqtt": {"topic": "cmd", "payload": "on"}}},
                      {"expect": {"mqtt": {"topic": "sensors/#", "payload": "^2"}}}]
    assert problems_for(tmp_path, mutate) == []


def test_link_step_needs_a_network_board(tmp_path):
    ps = problems_for(tmp_path, lambda s: s["steps"].append({"at": "3s", "link": "down"}))
    assert ps == ["steps[3].link: needs a qemu board with network: user or an Ethernet part (w5500)"]


def test_request_port_must_be_served(tmp_path):
    def add(s):
        s["board"].update(engine="qemu", machine="esp32", network="user", serve=[80])
        s["board"].pop("platform", None); s["board"].pop("uart", None)
        s["steps"].append({"request": {"http": {"port": 8080, "path": "/"}}})
    ps = problems_for(tmp_path, add)
    assert any("request.http.port: 8080 is not in board.serve (80)" in p for p in ps), ps


def test_serve_needs_a_network_board(tmp_path):
    ps = problems_for(tmp_path, lambda s: s["board"].update(serve=[80]))
    assert any("serve" in p for p in ps), ps


@pytest.mark.parametrize("engine,name,ok", [
    ("renode", "PA0", True), ("renode", "PH15", True), ("renode", "PC16", False), ("renode", "GPIO2", False),
    ("qemu", "GPIO0", True), ("qemu", "GPIO39", True), ("qemu", "GPIO49", False), ("qemu", "PA0", False)])
def test_pin_names(engine, name, ok):
    from simora.pins import parse
    assert (parse(name, engine) is not None) is ok


def test_wrong_pin_name_is_reported(tmp_path):
    ps = problems_for(tmp_path, lambda s: s["steps"].append({"at": "3s", "drive": {"GPIO0": 1}}))
    assert ps == ["steps[3]: pin 'GPIO0' is not a pin of a renode board (PA0..PH15, SAM D21 to PB31, GPIO1_IO00..GPIO5_IO31, P0.00..P1.15)"]


@pytest.mark.parametrize("pin,ch", [("PA0", 0), ("PA7", 7), ("PB1", 9), ("PC5", 15), ("PA8", None), ("PB2", None), ("GPIO4", None)])
def test_adc_channels(pin, ch):
    from simora.engines.renode import adc_channel
    assert adc_channel(pin) == ch


def test_analog_step_checks_pin_and_board(tmp_path):
    assert problems_for(tmp_path, lambda s: s["steps"].append({"analog": {"PA1": 1.2}})) == []
    ps = problems_for(tmp_path, lambda s: s["steps"].append({"analog": {"PA9": 1.2}}))
    assert any("PA9: not an ADC1 input" in p for p in ps), ps
    def esp(s):
        s["board"].update(engine="qemu", machine="esp32"); s["board"].pop("platform"); s["board"].pop("uart")
        s["steps"].append({"analog": {"PA1": 1.2}})
    assert any("not an ADC pin of the ESP32 (" in p for p in problems_for(tmp_path, esp))
    def esp_pin(pin):
        def f(s):
            s["board"].update(engine="qemu", machine="esp32"); s["board"].pop("platform"); s["board"].pop("uart")
            s["steps"].append({"analog": {pin: 1.2}})
        return f
    assert problems_for(tmp_path, esp_pin("GPIO34")) == []
    assert any("not an ADC pin" in p for p in problems_for(tmp_path, esp_pin("GPIO21")))
    def s3(pin):
        def f(s):
            s["board"].update(engine="qemu", machine="esp32s3"); s["board"].pop("platform"); s["board"].pop("uart")
            s["steps"].append({"analog": {pin: 1.2}})
        return f
    assert problems_for(tmp_path, s3("GPIO4")) == []
    assert any("not an ADC pin of the ESP32-S3" in p for p in problems_for(tmp_path, s3("GPIO30")))


def test_pwm_measured_from_pin_edges(tmp_path):
    from simora.runner import Run
    r = Run.__new__(Run)
    r._pin_since = 0.0
    # 1 kHz, 25 % high, starting low
    ev = []
    for k in range(4):
        t = 0.001 * k
        ev += [("PB10", 1, t, 0), ("PB10", 0, t + 0.00025, 1)]
    r.pin_events = ev
    duty, hz = r._pwm("PB10")
    assert abs(duty - 25) < 1e-6 and abs(hz - 1000) < 1e-6
    r._pin_since = 0.0025
    assert r._pwm("PB10") is None   # less than one full period after the step began
    assert r._pwm("PB6") is None


def test_timer_hz_only_on_renode(tmp_path):
    assert problems_for(tmp_path, lambda s: s["board"].update(timer_hz=100000000)) == []
    def esp(s):
        s["board"].update(engine="qemu", machine="esp32", timer_hz=1000000); s["board"].pop("platform"); s["board"].pop("uart")
        s["board"].pop("parts")
    assert any("timer_hz" in p for p in problems_for(tmp_path, esp))


@pytest.mark.parametrize("what", [{"uart": "boot"}, {"pwm": {"pin": "GPIO5"}}])
def test_absent_needs_within(what):
    good = {"expect": {**what, "absent": True, "within": "2s"}}
    bad = {"expect": {**what, "absent": True}}
    sc = {"board": {"name": "b", "engine": "qemu", "machine": "esp32"}, "firmware": "f.elf", "steps": [good]}
    assert schema_problems(sc, "scenario") == []
    sc["steps"] = [bad]
    assert any("within" in p for p in schema_problems(sc, "scenario"))


def test_modbus_devices_must_exist():
    sc = {"board": {"name": "b", "engine": "qemu", "machine": "esp32"}, "firmware": "f.elf",
          "services": {"modbus": {"uart": 2, "devices": {"meter": {"unit": 1, "input": {"start": 0, "values": [1]}}}}},
          "steps": [{"modbus": {"device": "meter", "input": {"start": 0, "values": [5]}}},
                    {"expect": {"modbus": {"device": "meter", "read": "input"}}}]}
    assert schema_problems(sc, "scenario") == []
    sc["steps"].append({"expect": {"modbus": {"device": "pump", "write": "holding"}}})
    sc["steps"].append({"expect": {"modbus": {"device": "meter"}}})   # read, write or exception missing
    assert schema_problems(sc, "scenario")


def test_dac_expectation(tmp_path):
    def good(s):
        s["board"] = {"engine": "qemu", "machine": "esp32"}
        s["steps"] = [{"expect": {"dac": {"pin": "GPIO25", "min": [0, 30], "max": [3270, 3300]}, "within": "2s"}}]
    assert problems_for(tmp_path, good) == []

    def empty(s):
        good(s)
        s["steps"] = [{"expect": {"dac": {"pin": "GPIO25"}}}]
    assert problems_for(tmp_path, empty)


def test_driver_evidence_refuses_a_firmware_older_than_its_sources(tmp_path):
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("driver_evidence", Path(__file__).resolve().parents[1] / "checks" / "driver_evidence.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    files = {n: tmp_path / n for n in ("verino/src/a.cpp", "drivers/drivers/x/src/x.cpp", "drivers/drivers/other/src/o.cpp", "spike/src/app.cpp", "spike/fw.elf", "spike/sim/s.yaml")}
    for f in files.values():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("firmware: ../fw.elf\n")
        os.utime(f, (100, 100))
    sc, fw = files["spike/sim/s.yaml"], files["spike/fw.elf"]

    def old():
        return mod.stale(sc, ["x"], tmp_path / "verino", tmp_path / "drivers")
    assert old() is None
    os.utime(files["drivers/drivers/other/src/o.cpp"], (300, 300))   # not a part of this firmware
    assert old() is None
    for name in ("verino/src/a.cpp", "drivers/drivers/x/src/x.cpp", "spike/src/app.cpp"):
        os.utime(files[name], (200, 200))
        assert old() == f"{files[name].name} is newer"
        os.utime(files[name], (100, 100))
    other = tmp_path / "verino/src/backends/mcuxpresso.cpp"
    other.parent.mkdir()
    other.write_text("")
    assert old() == "mcuxpresso.cpp is newer"
    sc.write_text("firmware: ../fw.elf\nboard: {engine: qemu}\n")
    os.utime(sc, (100, 100))
    assert old() is None   # not built for an Espressif chip
    other.rename(other.with_name("espidf.cpp"))
    assert old() == "espidf.cpp is newer"
    fw.unlink()
    assert old() == "no firmware"


def test_driver_evidence_flags_a_missing_scenario(tmp_path):
    import importlib.util
    import json
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("driver_evidence", Path(__file__).resolve().parents[1] / "checks" / "driver_evidence.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    lib = tmp_path / "drivers" / "demo"
    lib.mkdir(parents=True)
    (lib / "library.json").write_text(json.dumps({"verino": {"level": "sim", "sim": [
        {"example": "nowhere", "scenario": "scenario.yaml", "models": {}}]}}))
    assert any("not found" in p for p in mod.check(tmp_path, tmp_path))

    def problems(name, entry):   # real spikes, a made-up drivers repository
        f = tmp_path / name / "drivers" / name / "library.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"verino": {"level": "sim", "sim": [entry] if entry else []}}))
        return mod.check(tmp_path / name, tmp_path)
    dht = {"example": "gpio-dht", "scenario": "scenario-esp32.yaml"}
    assert problems("dht", {**dht, "models": {"dht22": "0.1.0"}}) == []
    assert problems("dht", {**dht, "models": {"room": "0.1.0"}}) == ["dht: model 'room' missing"]   # a part's name
    assert problems("tm1637", {"example": "tm1637", "checklist": True}) == []
    assert problems("motor", {"example": "motor", "checklist": True})   # that spike has no failing twin
    assert problems("tm1637", None) == ["tm1637: level sim without sim evidence"]


def test_driver_matrix_wants_every_family_or_a_reason():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))
    import driver_evidence as mod
    boards = {"esp32-oled": "xtensa", "esp32s3-accel": "s3", "esp32dev-weather": "xtensa", "esp32": "xtensa", "esp32c3-spi": "riscv",
              "esp32c3": "riscv", "blackpill": "f4", "blackpill-spi": "f4", "nucleo_g071rb": "g0", "nucleo-g474re-i2c-air": "g4", "nucleo-c071rb-i2c-air": "c0", "nucleo-l476rg-spi": "l4",
              "bluepill_f103c8": "f1", "nucleo-f767zi-i2c-env": "f7", "nucleo-h743zi-spi": "h7", "mimxrt1064-evk-spi": "rt", "numaker-m032se-spi": "m0", "zero-spi": "sam", "nucleo-u575zi-spi": None, "esp32c6": "c6", None: None}
    assert {b: mod.family(b) for b in boards} == boards
    full = {"xtensa", "s3", "riscv", "c5", "c6", "f4", "f7", "h7", "l4", "nrf", "rt", "m0", "sam"}
    assert mod.gaps({"a": full}, {}) == []
    assert mod.gaps({"a": full - {"l4", "h7"}}, {}) == ["a: no evidence on h7", "a: no evidence on l4", "a: no evidence on more-stm32"]
    assert mod.gaps({"a": full - {"riscv"}}, {"a": {"riscv": "why"}}) == []
    assert len(mod.gaps({"a": full}, {"a": {"riscv": "why"}, "b": {"f4": "why"}})) == 2   # reasons nobody needs


def test_imxrt_adc_pads():
    from simora.engines.renode import imxrt_adc
    assert imxrt_adc("GPIO1_IO27") == (1, 0)      # GPIO_AD_B1_11, ADC1 channel 0
    assert imxrt_adc("GPIO1_IO31") == (2, 4)      # GPIO_AD_B1_15, ADC2 channel 4
    assert imxrt_adc("GPIO1_IO00") is None
    assert imxrt_adc("GPIO2_IO27") is None


def test_psram_board_fields():
    assert schema_problems({"engine": "qemu", "machine": "esp32s3", "psram_mb": 8, "psram_octal": True}, "board") == []
    assert schema_problems({"engine": "qemu", "machine": "esp32", "psram_mb": 4}, "board") == []
    assert schema_problems({"engine": "qemu", "machine": "esp32", "psram_mb": 3}, "board")   # twin: not a PSRAM size


def test_motor_expectation_needs_a_driver_chip(tmp_path):
    def add(expect):
        def mutate(s):
            s["board"]["parts"].append({"name": "drive", "model": "drv8830", "bus": "i2c1", "address": 0x60})
            s["steps"].append({"expect": {"motor": expect}})
        return mutate
    assert problems_for(tmp_path, add({"device": "drive", "rpm": [100, 120]})) == []
    assert problems_for(tmp_path, add({"device": "bme280", "mode": "coast"})) == [
        "steps[3].expect.motor.device: 'bme280' is not a motor driver chip (motor drivers: drive)"]
    assert problems_for(tmp_path, add({"device": "drive"}))


def test_only_the_s3_has_gpio40_and_higher():
    from simora.pins import fits, parse
    assert parse("GPIO47", "qemu") == 47 and parse("GPIO49", "qemu") is None and parse("GPIO47", "esp-emu") == 47
    assert fits("GPIO48", {"engine": "qemu", "machine": "esp32s3"})
    assert not fits("GPIO40", {"engine": "qemu", "machine": "esp32"}) and not fits("GPIO40", {"engine": "qemu"})
    for machine, last in (("esp32", 39), ("esp32s3", 48), ("esp32c3", 21), ("esp32c5", 28), ("esp32c6", 30)):   # esp-emu: the pads the chip has
        assert fits(f"GPIO{last}", {"engine": "esp-emu", "machine": machine}) and not fits(f"GPIO{last + 1}", {"engine": "esp-emu", "machine": machine})
    assert not fits("GPIO24", {"engine": "esp-emu", "machine": "esp32"}) and not fits("GPIO22", {"engine": "esp-emu", "machine": "esp32s3"})
    assert fits("GPIO39", {"engine": "qemu", "machine": "esp32"}) and not fits("PA0", {"engine": "qemu"})


def test_the_f767_board_file_is_known_as_an_f7():
    from simora.stm32gen import family_of
    assert family_of("simora:stm32f767.repl") == "f7" and family_of("stm32:STM32F411CE") == "f4" and family_of("simora:other.repl") is None


def test_a_part_on_gpio40_needs_an_s3(tmp_path):
    def on(machine):
        def m(s):
            s["board"] = {"engine": "qemu", "machine": machine, "parts": [{"name": "adc", "model": "mcp3008", "bus": "spi2", "cs": "GPIO41"}]}
            s["steps"] = [{"expect": {"uart": "x", "within": "1s"}}]
        return [p for p in problems_for(tmp_path, m) if "GPIO41" in p]
    assert on("esp32") == ["board.parts[0]: only the ESP32-S3 has a GPIO41"] and on("esp32s3") == []


def test_adc_channels_of_the_g071():
    """Every ADC input of the STM32G071 (DS12232): PB10 to PB12, PC4 and PC5 were missing until every pin was run."""
    from simora.engines.renode import adc_channel
    want = {f"PA{n}": n for n in range(8)} | {"PB0": 8, "PB1": 9, "PB2": 10, "PB7": 11, "PB10": 11, "PB11": 15, "PB12": 16, "PC4": 17, "PC5": 18}
    assert {p: adc_channel(p, "g0") for p in want} == want and adc_channel("PC3", "g0") is None


def test_the_esp32_efuse_holds_the_adc_reference():
    """ADC_VREF is BLK0 word 4, bits 8 to 12, sign and magnitude in 7 mV steps from 1100 mV; 0 means the chip was never calibrated."""
    import struct
    from simora.engines.qemu import esp32_efuse_image
    field = struct.unpack("<31I", esp32_efuse_image(bytes(6)))[4] >> 8 & 0x1F
    assert field and 1100 + 7 * (field & 0xF) * (-1 if field & 0x10 else 1) == 1100


def test_the_esp32s3_efuse_holds_the_adc_calibration():
    """Read as esp_efuse_rtc_calib_get_cal_voltage() reads it (ESP-IDF, esp32s3): the codes at 850 mV of the nominal ranges, the same on both units."""
    from simora.engines.qemu import S3_ADC_NOMINAL_MV, esp32s3_efuse_image
    image = esp32s3_efuse_image(bytes.fromhex("240ac4010203"))
    assert len(image) == 4 * (6 + 6 + 9 * 8) and image[24:30] == bytes.fromhex("030201c40a24")   # MAC: the last byte lowest
    blk1, blk2 = int.from_bytes(image[24:48], "little"), int.from_bytes(image[48:80], "little")
    field = lambda at, bits: blk2 >> at & ((1 << bits) - 1)   # noqa: E731
    assert field(128, 2) == 1   # BLK_VERSION_MAJOR: ADC calib V1
    one = [0, 0, 0, field(225, 8) + 900]
    one[2] = field(217, 8) + one[3] + 800
    one[1] = field(209, 8) + one[2] + 700
    one[0] = field(201, 8) + one[1] + 800
    two = [one[0] - field(233, 8) + 40, one[1] - field(241, 7) + 10, one[2] - field(248, 7) + 20, one[3] - (blk1 >> 186 & 63) + 15]
    assert one == two == [round(4095 * 850 / mv) for mv in S3_ADC_NOMINAL_MV]
    assert not any(esp32s3_efuse_image(bytes(6), calibrated=False))
    assert not esp32_adc_vref(calibrated=False) and esp32_adc_vref()


def esp32_adc_vref(**kw) -> int:
    import struct

    from simora.engines.qemu import esp32_efuse_image
    return struct.unpack("<31I", esp32_efuse_image(bytes(6), **kw))[4] >> 8 & 0x1F


def test_a_chip_without_adc_calibration_is_one_of_qemus(tmp_path):
    f = tmp_path / "s.yaml"
    (tmp_path / "f.elf").write_bytes(b"")
    for machine, ok in (("esp32", True), ("esp32s3", True), ("esp32c3", False)):
        f.write_text(f"board: {{name: b, engine: qemu, machine: {machine}, adc_calibrated: false}}\nfirmware: f.elf\ntimeout: 1s\nsteps:\n  - analog: {{GPIO4: 1.0}}\n")
        assert any("adc_calibrated" in str(x) for x in check(f)[2]) != ok


@pytest.mark.parametrize("machine, pin", [("esp32", "GPIO34"), ("esp32s3", "GPIO1"), ("esp32c3", "GPIO0")])
def test_an_analog_step_without_gpio_parts(tmp_path, machine, pin):
    """The runner crashed on these (a name imported only when the board has GPIO parts); a stale report hid it on the development machine."""
    f = tmp_path / "s.yaml"
    (tmp_path / "f.elf").write_bytes(b"")
    f.write_text(f"board: {{name: b, engine: qemu, machine: {machine}}}\nfirmware: f.elf\ntimeout: 1s\nsteps:\n  - analog: {{{pin}: 1.0}}\n")
    assert check(f)[2] == []


def test_a_key_that_is_there_twice_is_an_error(tmp_path):
    """YAML keeps the last one: the steps of the first list would never run and the scenario still pass."""
    f = tmp_path / "s.yaml"
    f.write_text("board: {engine: qemu}\nfirmware: x.elf\nsteps:\n  - expect: {uart: a}\ntimeout: 1s\nsteps:\n  - expect: {uart: b}\n")
    _, _, problems = check(f)
    assert len(problems) == 1 and "key 'steps' is there twice (first in line 3)" in problems[0]
    (tmp_path / "b.yaml").write_text("engine: qemu\nengine: renode\n")
    f.write_text("board: b.yaml\nfirmware: x.elf\nsteps:\n  - expect: {uart: a}\n")
    _, _, problems = check(f)
    assert any("key 'engine' is there twice (first in line 1)" in p for p in problems)


def test_a_service_uart_beside_a_console_on_lpuart1():
    from simora.check import service_uart
    g071 = {"platform": "stm32:STM32G071RB", "uart": "lpuart1"}
    assert service_uart(g071, 1) == "usart1" and service_uart(g071 | {"uart": "usart1"}, 1) == "usart1"   # the twin: here it is the console
    assert service_uart({"platform": "platforms/boards/mimxrt1064_evk.repl", "uart": "lpuart1"}, 1) == "lpuart1"
    assert service_uart({"platform": "platforms/cpus/nrf52840.repl", "uart": "uart0"}, 1) == "uart1"


def test_the_usb_console_is_for_the_chips_that_have_the_unit(tmp_path):
    p = tmp_path / "s.yaml"
    for board, told in (("machine: esp32c3, uart: usb", []), ("machine: esp32s3, uart: usb", []), ("machine: esp32, uart: usb", ["board.uart: usb is the USB serial unit"]),
                        ("machine: esp32c3", ["steps[0].usb: the cable"])):
        p.write_text(f"board: {{name: n, engine: qemu, {board}}}\nfirmware: f.elf\nsteps:\n  - usb: closed\n")
        got = [m for m in check(p)[2] if "usb" in m]
        assert len(got) == len(told) and all(g.startswith(t) for g, t in zip(got, told)), got
    for step, told in (("expect: {uart: x}", 0), ("usb: closed", 1)):      # esp-emulator: the console, but no cable
        p.write_text(f"board: {{name: n, engine: esp-emu, machine: esp32c6, uart: usb}}\nfirmware: f.elf\nsteps:\n  - {step}\n")
        assert len([m for m in check(p)[2] if "usb" in m]) == told
    for chip, right in (("STM32F411CE", True), ("STM32L476RG", True), ("STM32G071RB", False), ("STM32F103C8", True)):   # the full-speed unit
        p.write_text(f"board: {{name: n, engine: renode, platform: 'stm32:{chip}', uart: usb}}\nfirmware: f.elf\nsteps:\n  - usb: closed\n")
        assert [m for m in check(p)[2] if m.startswith("board.uart: usb")] == [] if right else [m for m in check(p)[2] if m.startswith("board.uart: usb")], chip
