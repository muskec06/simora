# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A power cut in a live session: what the user holds or set reaches the next engine, what the board showed starts again."""
from types import SimpleNamespace

import yaml

from simora.live import LiveSession


class Engine:
    schedules_inputs = False

    def __init__(self):
        self.calls, self.analog_events = [], []

    def drive(self, pin, level):
        self.calls.append(("drive", pin, level))

    def analog(self, pin, volts):
        self.calls.append(("analog", pin, volts))


def session(tmp_path):
    (tmp_path / "f.elf").write_bytes(b"\x7fELF")
    spec = {"board": {"name": "b", "engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1", "parts": [],
                      "gpio_parts": [{"name": "key", "type": "button", "pin": "PA0"}, {"name": "lamp", "type": "led", "pin": "PA5"},
                                     {"name": "knob", "type": "pot", "pin": "PA1"}, {"name": "clock", "type": "tm1637", "pin": "PB0", "pins": {"clk": "PB0", "dio": "PB1"}}]},
            "firmware": "f.elf", "live": True}
    (tmp_path / "s.yaml").write_text(yaml.safe_dump(spec))
    s = LiveSession(tmp_path / "s.yaml", tmp_path / "out", exe="none")   # no engine is started
    s.run.engine = Engine()

    def cycle():
        s.run.engine, s.run.t0 = Engine(), s.run.vt
    s.run.power_cycle = cycle
    s.said = []
    s.listeners.append(s.said.append)
    return s


def test_the_world_stays_and_the_outputs_start_again(tmp_path):
    s = session(tmp_path)
    s._apply_inputs()
    s.part("key", 1)
    s.part("knob", 0.5)
    s._apply_inputs()
    held = {c[1]: c for c in s.run.engine.calls}   # the last word on each pin
    s._pwm_sent["PA5"], old = (50, 1000), s._tm1637["clock"]
    s.run.vt = 7.0
    s.power()
    s._apply_inputs()
    assert {c[1]: c for c in s.run.engine.calls} == held and len(s.run.engine.calls) == len(held)
    assert not s._pwm_sent and s._tm1637["clock"] is not old
    assert [m["t"] for m in s.said if m["t"] in ("power", "error")] == ["power"]


def test_analog_records_keep_the_session_time(tmp_path):
    s = session(tmp_path)
    s.run.t0 = 10.0
    s.run.engine = SimpleNamespace(analog_events=[("PA1", 1.5, 0.25)])
    assert s._analog_events(10.0, 10.5) == [("PA1", 1.5, 10.25)]


def test_a_paused_board_keeps_its_power(tmp_path):
    s = session(tmp_path)
    s.running.clear()
    s.power()
    s._apply_inputs()
    assert "paused" in next(m for m in s.said if m["t"] == "error")["error"]
