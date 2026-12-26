# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The battery estimate of a live session (simora/livebattery.py), without an engine."""
import asyncio
import types

import pytest
import yaml

from simora.battery import currents
from simora.bench import Bench
from simora.live import LiveSession


class Engine:
    """Half of the time idle, the rest in STOP."""
    def __init__(self):
        self.now = 0.0

    def power_time(self):
        return {"idle": self.now / 2, "light": self.now / 2, "deep": 0.0}


def session(tmp_path, platform="stm32:STM32L476RG", engine="renode"):
    (tmp_path / "f.elf").write_bytes(b"\x7fELF")
    spec = {"board": {"name": "b", "engine": engine, "platform": platform, "uart": "usart2", "parts": []}, "firmware": "f.elf", "live": True}
    (tmp_path / "s.yaml").write_text(yaml.safe_dump(spec))
    s = LiveSession(tmp_path / "s.yaml", tmp_path / "out", exe="none")   # no engine is started
    s.run.engine, s.said = Engine(), []
    s.listeners.append(s.said.append)
    return s


def go(s, seconds):
    for _ in range(round(seconds * 10)):
        r = s.run
        r.engine.now = r.vt = round(r.vt + 0.1, 6)
        if r.battery:
            r.battery.slice(r.power, r.engine, r.models, r.vt)
        s._battery_changes()


def half(chip):
    c = currents(chip)
    return (c["idle"] + c["light"]) / 2


def test_a_message_each_second_from_two_seconds_on(tmp_path):
    s = session(tmp_path)
    go(s, 6)
    assert [m["t"] for m in s.said] == ["battery"] * len(s.said) and 3 <= len(s.said) <= 4
    assert s.said[-1]["from_s"] == pytest.approx(2.0, abs=0.11) and s.said[-1]["average_ma"] == pytest.approx(half("stm32l476"), rel=0.01)


def test_the_average_starts_again(tmp_path):
    s = session(tmp_path)
    go(s, 6)
    s._battery_again()
    assert s.battery_now is None
    s.run.engine.power_time = lambda n=s.run.engine.now, e=s.run.engine: {"idle": n / 2, "light": n / 2 + e.now - n, "deep": 0.0}   # asleep from here on
    go(s, 3)
    assert s.battery_now["from_s"] >= 6 and s.battery_now["average_ma"] == pytest.approx(currents("stm32l476")["light"], rel=0.05)


@pytest.mark.parametrize("platform, engine", [("esp32c5", "esp-emu"), ("mimxrt1064", "renode")])
def test_a_chip_without_numbers_says_so_once(tmp_path, platform, engine):
    s = types.SimpleNamespace(run=types.SimpleNamespace(board={"engine": engine, "platform": platform}, battery=None, vt=0.0), said=[])
    s.emit = s.said.append
    LiveSession._battery_setup(s)
    for vt in (0.1, 5.0, 9.0):
        s.run.vt = vt
        LiveSession._battery_changes(s)
    assert len(s.said) == 1 and "unknown" in s.said[0] and s.run.battery is None


def test_the_assistants_tool(tmp_path):
    s, bench = session(tmp_path), Bench(tmp_path / "w", None, lambda m: None)
    go(s, 5)
    bench.sess = s

    async def wait(seconds):
        s._battery_again()   # what the queued message does in the session's thread
        go(s, seconds)
    bench.wait_vt = wait
    r = asyncio.run(bench.tool_battery(10, mah=1000))
    assert r["average_ma"] == pytest.approx(half("stm32l476"), rel=0.01) and r["days"] == pytest.approx(1000 / r["average_ma"] / 24, rel=0.01) and r["seconds"] >= 10

    async def still(seconds):
        return []
    bench.wait_vt = still
    s.battery_now = None
    assert asyncio.run(bench.tool_battery(10)).startswith("error")   # paused: no old numbers
