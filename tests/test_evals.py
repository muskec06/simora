# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Evaluation checks (S3-06) on a fake session: parts by type, the model's own parts first, levels, serial;
plus the per-model summary. The selftest (`simora eval --selftest`) runs the real tasks on the engines."""
import asyncio

from simora import evals


class FakeRun:
    def __init__(self):
        self.uart, self.pin_level = [], {}


class FakeSess:
    def __init__(self, react):
        self.run, self.react = FakeRun(), react
        self.gpio = {"lamp": {"name": "lamp", "type": "led", "pin": "PB2"},
                     "led": {"name": "led", "type": "led", "pin": "PC13", "params": {"active": "low"}},
                     "key": {"name": "key", "type": "button", "pin": "PA4"}}

    def hello(self):
        return {"parts": [{"name": "env", "model": "bme280"}]}

    def part(self, name, value):
        self.react(self, name, value)

    def set(self, part, name, value):
        self.run.uart.append((0, f"T {value:.1f} C"))


class FakeBench:
    def __init__(self, sess):
        self.sess = sess
        self.thread = type("T", (), {"is_alive": lambda self: True})()

    async def wait_vt(self, s):
        return []


def toggling(sess, name, value):   # a press flips the lamp
    if name == "key" and value == 1:
        sess.run.pin_level["PB2"] = 1 - sess.run.pin_level.get("PB2", 0)


def following(sess, name, value):  # the lamp follows the key: no toggle
    if name == "key":
        sess.run.pin_level["PB2"] = int(value)


CHECKS = [{"has": {"type": "led"}}, {"toggles": {"type": "led"}, "by": {"type": "button"}},
          {"set": {"model": "bme280", "input": "temperature_c", "value": 31}}, {"serial": r"31\.0 C"}]


def run(react, parts):
    sess = FakeSess(react)
    sess.run.pin_level["PB2"], sess.run.pin_level["PC13"] = 0, 0   # PC13 low: the board LED reads "on"
    return asyncio.run(evals.Check(FakeBench(sess), parts).run(CHECKS))


def test_checks_pass_on_a_toggling_lamp():
    res = run(toggling, [{"name": "lamp", "type": "led"}, {"name": "key", "type": "button"}])
    assert [r["ok"] for r in res] == [True, True, True, True], res


def test_twin_a_lamp_that_follows_the_key_fails_the_toggle():
    res = run(following, [{"name": "lamp", "type": "led"}, {"name": "key", "type": "button"}])
    assert [r["ok"] for r in res] == [True, False, True, True], res


def test_the_board_led_counts_only_when_the_model_added_none():
    sess = FakeSess(toggling)
    sess.run.pin_level.update(PB2=0, PC13=0)
    own = asyncio.run(evals.Check(FakeBench(sess), [{"name": "lamp", "type": "led"}]).run([{"is_on": {"type": "led"}}]))
    assert not own[0]["ok"]        # lamp is off; the board LED (active low, on) is not the model's
    board = asyncio.run(evals.Check(FakeBench(sess), []).run([{"is_on": {"type": "led"}}]))
    assert board[0]["ok"]


def test_summary_ranks_by_passes_then_score_then_cost():
    st = {"calls": 3, "build_failures": 1}
    rs = [{"model": "a", "pass": True, "score": 1.0, "seconds": 10, "cost_usd": 0.5, "stats": st},
          {"model": "a", "pass": False, "score": 0.5, "seconds": 5, "cost_usd": 0.5, "stats": st},
          {"model": "b", "pass": True, "score": 1.0, "seconds": 9, "cost_usd": 0.1, "stats": st},
          {"model": "b", "pass": True, "score": 1.0, "seconds": 9, "cost_usd": 0.1, "stats": st}]
    s = evals.summary(rs)
    assert [x["model"] for x in s] == ["b", "a"]
    assert s[1] == {"model": "a", "tasks": 2, "passed": 1, "score": 0.75, "seconds": 15, "cost_usd": 1.0, "calls": 6,
                    "build_failures": 2}


def test_every_task_has_checks_a_reference_and_a_broken_app():
    tasks = evals.load_tasks()
    assert len(tasks) >= 5
    for t in tasks:
        assert t["checks"] and t["reference"]["app"] and "parts" in t["reference"] and t["broken"] and t["prompt"], t["id"]


def test_a_cost_limit_stops_before_the_next_run(tmp_path, monkeypatch):
    calls = []

    async def fake_run(task, model, work, pool):
        calls.append(task["id"])
        return {"task": task["id"], "model": "m", "pass": True, "score": 1.0, "seconds": 1, "cost_usd": 0.6,
                "stats": {"calls": 1, "build_failures": 0}, "checks": [], "transcript": []}
    monkeypatch.setattr(evals, "run_task", fake_run)
    tasks = [{"id": f"t{i}", "title": "t", "board": "b", "prompt": "p"} for i in range(4)]
    m = type("M", (), {"id": "m"})()
    doc = asyncio.run(evals.run_all([m], tasks, tmp_path, None, say=lambda s: None, max_cost=1.0))
    assert calls == ["t0", "t1"] and len(doc["results"]) == 2   # 0.6 + 0.6 >= 1.0: no third run


def test_mqtt_checks_see_the_device_and_not_the_user():
    sess = FakeSess(toggling)
    broker = type("B", (), {})()
    broker.messages = [{"client": "node", "topic": "greenhouse/temp", "payload": "27.5"},
                       {"client": "user", "topic": "greenhouse/heater", "payload": "on"}]
    sess.run.services = {"mqtt": broker}
    ck = evals.Check(FakeBench(sess), [])
    res = asyncio.run(ck.run([{"mqtt_seen": {"topic": "greenhouse/temp", "payload": r"^27\.5"}},
                              {"mqtt_seen": {"topic": "greenhouse/heater", "payload": "on"}, "within": 0}]))
    assert [r["ok"] for r in res] == [True, False]   # twin: the user's own publish does not count


def test_modbus_coil_check_reads_what_the_device_wrote():
    sess = FakeSess(toggling)
    dev = type("D", (), {"tables": {"coils": {0: 1}}})()
    sess.run.services = {"modbus": type("M", (), {"devices": {"meter": dev}})()}
    res = asyncio.run(evals.Check(FakeBench(sess), []).run([{"modbus_coil": {"address": 0, "is": 1}},
                                                             {"modbus_coil": {"address": 0, "is": 0}}]))
    assert [r["ok"] for r in res] == [True, False]


class ClockBench(FakeBench):
    """Virtual time moves on each wait; a lamp with period_s blinks (0: steady)."""
    def __init__(self, sess, period_s=0.0):
        super().__init__(sess)
        sess.run.vt, self.period = 0.0, period_s

    async def wait_vt(self, s):
        r = self.sess.run
        r.vt += s
        if self.period:
            r.pin_level["PB2"] = int(r.vt / (self.period / 2)) % 2
        return []


def test_blinks_measures_the_rate_and_tells_steady_from_blinking():
    parts = [{"name": "lamp", "type": "led"}]
    check = [{"blinks": {"type": "led"}, "hz": [1.5, 2.5], "for": 2}, {"blinks": {"type": "led"}, "hz": [0, 0], "for": 1}]
    sess = FakeSess(toggling)
    blinking = asyncio.run(evals.Check(ClockBench(sess, 0.5), parts).run(check))
    assert [r["ok"] for r in blinking] == [True, False], blinking
    sess = FakeSess(toggling)
    sess.run.pin_level["PB2"] = 1
    steady = asyncio.run(evals.Check(ClockBench(sess), parts).run(check))
    assert [r["ok"] for r in steady] == [False, True], steady


def test_press_holds_the_button_for_the_given_time():
    seen = []
    sess = FakeSess(lambda s, name, value: seen.append((round(s.run.vt, 2), name, value)))
    res = asyncio.run(evals.Check(ClockBench(sess), []).run([{"press": {"type": "button"}, "hold": 2.5, "then": 0.3}]))
    assert res[0]["ok"] and seen == [(0.0, "key", 1.0), (2.5, "key", 0.0)], (res, seen)


def test_hard_selects_the_hard_tasks():
    hard = evals.load_tasks(["hard"])
    assert {"smart-button", "web-setpoint", "meter-gateway", "alarm-panel"} <= {t["id"] for t in hard}
    assert all(t.get("level") == "hard" for t in hard)


def test_lit_accepts_a_steady_or_a_blinking_led_and_not_a_dark_one():
    parts, check = [{"name": "lamp", "type": "led"}], [{"lit": {"type": "led"}, "for": 1}]
    sess = FakeSess(toggling)
    blinking = asyncio.run(evals.Check(ClockBench(sess, 0.5), parts).run(check))
    sess2 = FakeSess(toggling)
    sess2.run.pin_level["PB2"] = 0
    dark = asyncio.run(evals.Check(ClockBench(sess2), parts).run(check))
    assert blinking[0]["ok"] and not dark[0]["ok"], (blinking, dark)


def test_dark_fails_a_blinking_led():
    parts, check = [{"name": "lamp", "type": "led"}], [{"dark": {"type": "led"}, "for": 1}]
    blinking = asyncio.run(evals.Check(ClockBench(FakeSess(toggling), 0.5), parts).run(check))
    sess = FakeSess(toggling)
    sess.run.pin_level["PB2"] = 0
    dark = asyncio.run(evals.Check(ClockBench(sess), parts).run(check))
    assert not blinking[0]["ok"] and dark[0]["ok"], (blinking, dark)


def test_ram_max_reads_the_build_ram_line():
    size = ["RAM:   [=         ]   9.1% (used 11940 bytes from 131072 bytes)", "Flash: [          ]   4.7% (used 24856 bytes)"]
    ok = asyncio.run(evals.Check(ClockBench(FakeSess(toggling)), [], "", size).run([{"ram_max": 16384}, {"ram_max": 10000}]))
    assert [r["ok"] for r in ok] == [True, False], ok


def test_phone_checks_see_what_the_device_sent_after_the_last_input():
    sess = FakeSess(toggling)
    ble = type("P", (), {})()
    ble.ready, ble.events = False, [{"kind": "notify", "data": "online 1.2.3.4\n"}]

    def phone(action, data=""):
        ble.ready = action != "disconnect"
        ble.events.append({"kind": "notify", "data": "onl"})
        ble.events.append({"kind": "notify", "data": f"ine {data or action}"})
    sess.ble, sess.run.services = phone, {"ble": ble}
    ck = evals.Check(FakeBench(sess), [])
    res = asyncio.run(ck.run([{"phone": "connect"}, {"phone": {"write": "10.0.0.1"}}, {"phone_seen": r"^online 10\.", "within": 0},
                              {"phone_seen": r"1\.2\.3\.4", "within": 0}, {"phone": "disconnect"}, {"phone": {"write": "x"}}]))
    assert [r["ok"] for r in res[:4]] == [True, True, True, False]   # twin: what came before the last input does not count
    sess.run.services = {}
    assert not asyncio.run(ck.run([{"phone": "connect"}]))[0]["ok"]


def test_flash_check_counts_what_is_used_up_between_two_looks():
    sess = FakeSess(toggling)
    flash = bytearray(b"\xff" * 8192)
    ck = evals.Check(FakeBench(sess), [])
    assert not asyncio.run(ck.run([{"flash": "mark"}]))[0]["ok"]   # an engine whose flash cannot be read says so
    sess.run.engine = type("E", (), {"flash_read": lambda self, at, n: bytes(flash)})()
    first = asyncio.run(ck.run([{"flash": "mark"}, {"flash": {"max_bytes": 0}}]))
    flash[4096:4196] = bytes(100)   # a record of 100 bytes in erased flash
    then = asyncio.run(ck.run([{"flash": {"max_bytes": 128}}, {"flash": {"max_bytes": 64}}]))
    assert [r["ok"] for r in first + then] == [True, True, True, False]


def test_update_check_offers_the_changed_app_and_waits_for_its_state():
    sess = FakeSess(toggling)
    sess.listeners, bench, offered = [], FakeBench(sess), []

    async def offer(files, parts):
        offered.append(files["src/app.cpp"])
        for m in ({"t": "update", "state": "runs", "version": 2}, {"t": "update", "state": "runs", "version": 1, "went_back": True}):
            sess.listeners[-1](m)
        return {"ok": True}
    bench.offer_update = offer
    ck = evals.Check(bench, [], "constexpr int VERSION = 1;")
    res = asyncio.run(ck.run([{"offer": [r"VERSION = 1", "VERSION = 2"]}, {"update": {"state": "runs", "version": 1, "went_back": True}},
                              {"update": {"state": "kept"}, "within": 0}, {"offer": ["FIRMWARE = 1", ""]}]))
    assert offered == ["constexpr int VERSION = 2;"]
    assert [r["ok"] for r in res] == [True, True, False, False]


def test_signal_and_power_checks_drive_the_session():
    sess, done = FakeSess(toggling), []
    sess.feed = lambda name, signal, what=None: done.append((name, signal, what))
    sess.power = lambda: done.append("power")
    wave = {"offset": 600, "sine": {"amp": 400, "hz": 37}}
    res = asyncio.run(evals.Check(FakeBench(sess), []).run(
        [{"follow": {"model": "bme280", "input": "temperature_c"}, "signal": wave}, {"power": "cycle"}, {"follow": {"model": "lis3dh"}, "signal": wave}]))
    assert done == [("env", wave, "temperature_c"), "power"] and [r["ok"] for r in res] == [True, True, False]


def test_battery_check_takes_the_average_and_names_what_costs_most():
    async def tool(seconds):
        return {"average_ma": 0.92, "seconds": seconds, "shares": [{"what": "oled on", "ma": 0.91, "percent": 99.0}]}
    bench = FakeBench(FakeSess(toggling))
    bench.tool_battery = tool
    ok, bad = asyncio.run(evals.Check(bench, []).run([{"battery": {"max_ma": 1}, "for": 5}, {"battery": {"max_ma": 0.3}, "for": 5}]))
    assert ok["ok"] and not bad["ok"] and "oled on 0.91 mA" in bad["detail"]


def test_screen_check_reads_the_displays_switch():
    sess = FakeSess(toggling)
    sess.run.vt, sess.run.models = 0.0, {"oled": type("Oled", (), {"on": False})()}
    sess.hello = lambda: {"parts": parts}
    parts = [{"name": "oled", "model": "ssd1306"}]
    off, on, none = asyncio.run(evals.Check(FakeBench(sess), parts).run([{"screen": {"model": "ssd1306"}, "is": False}, {"screen": {"model": "ssd1306"}, "is": True},
                                                                        {"screen": {"model": "st7789"}, "is": False}]))
    assert off["ok"] and not on["ok"] and not none["ok"]
