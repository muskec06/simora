# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The estimate of the average current (simora/battery.py): the sums, the models' currents against their data sheets, the scenarios' bounds against the formula."""
from pathlib import Path

import pytest
import yaml

from simora.battery import Battery, chip_of, chip_shares, currents, estimate, judge, table
from simora.check import check as load
from simora.model import MODELS
from simora.model import load as model
from simora.powertime import PowerTime

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "spikes" / "battery" / "sim"


def draw(name, *actions):
    """The mean uA of a model: (seconds until it, bytes to write or None)."""
    m = model(name)
    m.used = {}
    for wait, data in actions:
        m.now += wait
        if data:
            m.i2c_write(bytes(data))
    return sum(m.used.values()) / m.now, m.used


def test_every_number_says_where_it_stands():
    for chip, c in table().items():
        assert c["source"] and "Table" in c["run_idle_where"] or "ICPU" in c["run_idle_where"], chip
        assert [x[0] for x in c["run_idle"]] == sorted(x[0] for x in c["run_idle"]), chip
        assert all(run > (idle or 0) for _, run, idle in c["run_idle"]), chip
        states = [c[k] for k in ("light", "deep") if k in c]       # the M031 has one kind of sleep here
        assert states and all("p. " in x[1] for x in states), chip
        ma = [c["run_idle"][0][1], *(x[0] for x in states)]
        assert ma == sorted(ma, reverse=True) and len(set(ma)) == len(ma), chip
        assert any(x[0] == c["mhz"] for x in c["run_idle"]), chip
    for f in MODELS.glob("*.yaml"):
        cur = dict(yaml.safe_load(f.read_text()).get("current", {}))
        if cur:
            assert cur.pop("source")
            assert all(len(v) == 2 and v[1] for v in cur.values()), f.name


@pytest.mark.parametrize("board, chip", [({"machine": "esp32"}, "esp32"), ({"machine": "esp32s3"}, "esp32s3"), ({"platform": "stm32:STM32F411CE"}, "stm32f411"),
                                         ({"platform": "simora:stm32h743.repl"}, "stm32h743"), ({"platform": "platforms/cpus/nrf52840.repl"}, "nrf52840"),
                                         ({"platform": "stm32:STM32F302R8"}, None)])
def test_the_chip_of_a_board(board, chip):
    assert chip_of(board) == chip


def test_the_next_faster_line_of_the_table():
    assert currents("esp32c3", 80)["run"] == 17 and currents("esp32c3", 81)["run"] == 23 and currents("esp32c3")["mhz"] == 160


def test_the_states_and_the_radio_add_up():
    ma = currents("esp32c3")
    shares, unknown = chip_shares("esp32c3", {"run": 1.0, "idle": 2.0, "light": 3.0, "deep": 4.0, "radio": 1.5})
    assert not unknown and sum(shares.values()) == pytest.approx(
        (ma["run"] + 2 * ma["idle"] + 3 * ma["light"] + 4 * ma["deep"] + 1.5 * (ma["radio"] - ma["idle"])) / 10)


def test_what_the_data_sheet_does_not_give():
    t = {"run": 0.1, "idle": 0.5, "light": 9.4, "deep": 0.0}
    shares, unknown = chip_shares("nrf52840", t)
    assert unknown == ["chip idle"] and "no current for chip idle" in judge({"mah": 1, "days": 1}, estimate(shares, unknown, 1))
    assert chip_shares("nrf52840", {**t, "idle": 0.01})[1] == []


def test_judge_names_what_costs_most():
    e = estimate({"chip run": 1.0, "display on": 3.0}, [], 960)
    assert e["days"] == 10 and e["shares"][0] == {"what": "display on", "ma": 3.0, "percent": 75.0}
    assert judge({"mah": 960, "days": 10}, e) == "" == judge({"average_ma": {"min": 3.9, "max": 4.1}}, e)
    assert "lasts 10 days, the scenario asks for 11. Most goes to display on: 3 mA, 75 %" in judge({"mah": 960, "days": 11}, e)
    assert "asks for 1 to 3" in judge({"average_ma": {"min": 1, "max": 3}}, e)


# Bosch BST-BMP280-DS001, table 12, p. 18: typical uA at one forced measurement a second, by the oversampling of pressure and temperature
@pytest.mark.parametrize("p, t, ua", [(1, 1, 2.74), (2, 1, 4.17), (3, 1, 7.02), (4, 1, 12.7), (5, 2, 24.8)])
def test_bmp280_gives_the_table_of_its_data_sheet(p, t, ua):
    mean, used = draw("bmp280", *[(1.0, (0xF4, t << 5 | p << 2 | 1))] * 11)
    assert used.keys() == {"sleep", "measuring"}
    assert (mean * 11 - 0.1) / 10 == pytest.approx(ua, rel=0.025)   # asleep in the first second


# Bosch BST-BME280-DS002, tables 2 to 4: one forced measurement a second takes 1.8 (T, H), 2.8 (T, P) and 1.0 uA (T); "typical", rounded
@pytest.mark.parametrize("hum, ctrl, ua", [(1, 0x21, 1.8), (0, 0x25, 2.8), (0, 0x21, 1.0)])
def test_bme280_against_its_data_sheet(hum, ctrl, ua):
    mean, _ = draw("bme280", (0.0, (0xF2, hum)), *[(1.0, (0xF4, ctrl))] * 11)
    assert (mean * 11 - 0.1) / 10 == pytest.approx(ua, abs=0.2)


def test_bme280_left_in_normal_mode():
    m = model("bme280")
    ms = {"start": 1.0, "temperature": 2.0, "pressure": 2.5, "humidity": 2.5}   # data sheet 9.1, oversampling 1
    mean, used = draw("bme280", (0.0, (0xF2, 1)), (0.0, (0xF4, 0x27)), (5.0, None))
    assert set(used) == {"normal mode"} and mean == pytest.approx((sum(m.ua(k) * v for k, v in ms.items()) + 0.5 * m.ua("standby")) / 8.5)


# Sensirion: SHT4x table 3 gives 2.3, 1.2 and 0.4 uA at one measurement a second, SHT3x table 3 gives 2 uA at the lowest repeatability
@pytest.mark.parametrize("name, cmd, ua", [("sht4x", (0xFD,), 2.3), ("sht4x", (0xF6,), 1.2), ("sht4x", (0xE0,), 0.4), ("sht3x", (0x24, 0x16), 2.0)])
def test_sensirion_against_their_data_sheets(name, cmd, ua):
    mean, used = draw(name, *[(1.0, cmd)] * 11)
    assert set(used) == {"idle", "measuring"} and mean * 1.1 == pytest.approx(ua, abs=0.25)


def test_a_display_costs_what_it_lights():
    def on(*cmds):
        return draw("ssd1306", (0.0, (0x00, *cmds)), (1.0, None))[0]
    dark, all_lit = on(0xA4, 0xAF), on(0x81, 0xFF, 0xA5, 0xAF)
    assert dark == 50 + 2 * 430 and all_lit - dark == pytest.approx(2 * 128 * 100)   # a row of 128 segments of 100 uA, the pump doubles the voltage
    assert on(0xAF, 0xAE) == 20


def test_other_parts_by_their_mode():
    assert draw("ina219", (1.0, (0, 0x39, 0x98)), (1.0, None))[1] == {"on": 700, "power-down": 6}
    assert draw("ina226", (1.0, (0, 0x41, 0x24)), (1.0, None))[1] == {"on": 330, "power-down": 0.5}
    used = draw("ads1115", (0.0, (1, 0x85, 0x83)), (1.0, None))[1]   # single shot at 128 samples a second
    assert used["converting"] == pytest.approx(150 / 128) and used["power-down"] == pytest.approx(0.5 * 127 / 128)
    assert draw("lis3dh", (1.0, (0x20, 0x57)), (1.0, None))[1] == {"power-down": 0.5, "normal": 20}   # 100 Hz


def test_a_radio_that_sleeps_and_listens():
    m = model("sx1262")
    m.used, m.now = {}, 1.0
    assert set(m.used) == {"standby"} and m.used["standby"] == pytest.approx(600)
    m.enter(5)
    m.now = 2.0
    assert m.used["RX"] == pytest.approx(8800)


class Engine:
    t = {"idle": 0.0, "light": 0.0, "deep": 0.0}

    def power_time(self):
        return self.t


def test_the_estimate_begins_at_from():
    b, e, m = Battery({"mah": 100, "days": 1, "from": "2s"}, {"machine": "esp32c3"}, 2.0), Engine(), model("aht20")
    s = model("ina219")
    b.attach({"meter": s, "air": m})
    m.now = s.now = 2.0
    b.slice(PowerTime(), e, {"meter": s, "air": m}, 2.0)   # two seconds of running are left out
    e.t = {"idle": 0.0, "light": 8.0, "deep": 0.0}
    m.now = s.now = 10.0
    r = b.report(PowerTime(), e, {"meter": s, "air": m}, 10.0)
    assert r["average_ma"] == pytest.approx(0.7 + currents("esp32c3")["light"]) and r["not_known"] == ["air"] and r["from_s"] == 2.0


def test_the_clock_that_the_firmware_set_picks_the_line_of_the_table():
    board = {"platform": "stm32:STM32F411CE"}
    power = type("P", (), {"summary": lambda self, engine, vt: {"run": vt, "idle": 0.0, "light": 0.0, "deep": 0.0}})()

    def mhz(told, **want):
        engine = type("E", (), {"stm32_clock": lambda self: {"core_hz": told} if told else None})()
        b = Battery(want, board)
        b.start = (0.0, {}, {})
        return b.report(power, engine, {}, 10.0)["chip_mhz"]
    slow, fast = mhz(16_000_000), mhz(100_000_000)
    assert slow < fast and slow == currents("stm32f411", 16)["mhz"] and fast == currents("stm32f411", 100)["mhz"]
    assert mhz(16_000_000, mhz=100) == fast   # what the scenario says wins


@pytest.mark.parametrize("board, key, says", [("engine: esp-emu, machine: esp32c6", "{mah: 1, days: 1}", "esp-emulator"),
                                              ("engine: renode, platform: 'simora:imxrt1064.repl', uart: lpuart1", "{mah: 1, days: 1}", "no data sheet currents"),
                                              ("engine: qemu, machine: esp32c3", "{days: 1, average_ma: {max: 1}}", "days needs mah"),
                                              ("engine: qemu, machine: esp32c3", "{mah: 1, days: 1}", "")])
def test_what_the_check_refuses(tmp_path, board, key, says):
    (tmp_path / "s.yaml").write_text(f"board: {{name: x, {board}}}\nfirmware: x.elf\nbattery: {key}\nsteps: [{{expect: {{uart: x}}}}]\n")
    found = [p for p in load(tmp_path / "s.yaml")[2] if p.startswith("battery")]
    assert bool(found) == bool(says) and says in "".join(found)


# spikes/battery/src/app.cpp: the work; the sensor's 20 ms and the UART's 10; the sleep. On the ESP32-C3 each wait ends at the next tick of 10 ms.
WORK, WAIT, REST, TICK = 0.050, 0.030, 1.9, 0.010
RHYTHMS = {"blackpill": ("light", False, 0), "nucleo_l476rg": ("light", False, 0), "nucleo_l476rg_deep": ("deep", False, 0), "esp32c3": ("light", True, 2)}


def formula(sc: dict, rest: str, display: bool, wait: float) -> float:
    ma, sensor, period = currents(chip_of(sc["board"])), model("bme280"), WORK + wait + REST
    mean = (ma["run"] * WORK + ma["idle"] * wait + ma[rest] * REST) / period
    mean += (sensor.ua("start") + 2 * sensor.ua("temperature") + 2.5 * sensor.ua("pressure") + 2.5 * sensor.ua("humidity")) / 1e6 / period + sensor.ua("sleep") / 1000
    if display:
        d = model("ssd1306")
        lit = d.ua("logic") + 2 * (d.ua("driver") + 128 * d.ua("segment") * 0x7F / 255)   # contrast after a reset
        mean += (lit * (WORK + wait) + d.ua("off") * REST) / 1000 / period
    return mean


@pytest.mark.parametrize("name", RHYTHMS)
def test_the_scenarios_ask_for_what_the_formula_gives(name):
    """average_ma of each rhythm: the formula from the same data sheets, 5 % around it (the code between work and sleep is in no formula)."""
    rest, display, late = RHYTHMS[name]
    sc = yaml.safe_load((SIM / f"scenario-{name}.yaml").read_text())
    low, high = 0.95 * formula(sc, rest, display, WAIT), 1.05 * formula(sc, rest, display, WAIT + late * TICK)
    lim = sc["battery"]["average_ma"]
    assert (lim["min"], lim["max"]) == (float(f"{low:.3g}"), float(f"{high:.3g}")), f"{low:.3g} {high:.3g}"
