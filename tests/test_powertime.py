# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How long the chip ran and slept (simora/powertime.py)."""
import pytest

from simora.check import check as load
from simora.powertime import PowerTime, judge


class Engine:
    def __init__(self, **t):
        self.t = t

    def power_time(self):
        return self.t


def test_the_states_add_up_to_the_run():
    t = PowerTime().summary(Engine(idle=2.0, light=3.0, deep=4.0, radio=1.5), 10.0)
    assert t == {"run": 1.0, "idle": 2.0, "light": 3.0, "deep": 4.0, "radio": 1.5}


def test_a_power_cut_keeps_what_the_old_engine_counted():
    p = PowerTime()
    p.engine_ends(Engine(idle=1.0, light=2.0, deep=0.0))
    assert p.summary(Engine(idle=0.5, light=1.0, deep=3.0), 10.0) == {"run": 2.5, "idle": 1.5, "light": 3.0, "deep": 3.0}


def test_an_engine_that_does_not_tell():
    assert PowerTime().summary(object(), 5.0) is None
    assert "did not tell" in judge({"deep": {"min": 1}}, None, 5.0)


@pytest.mark.parametrize("want, says", [({"deep": {"min": 40}}, ""), ({"deep": {"min": 41}}, "deep 40.0 %"), ({"run": {"max": 9}}, "at most 9 %"),
                                        ({"light": {"min": 29, "max": 31}, "idle": {"max": 20}}, "")])
def test_judge(want, says):
    why = judge(want, {"run": 1.0, "idle": 2.0, "light": 3.0, "deep": 4.0}, 10.0)
    assert says in why and bool(says) == bool(why)


@pytest.mark.parametrize("board, key, ok", [("engine: esp-emu, machine: esp32c6", "deep: {min: 1}", False), ("engine: qemu, machine: esp32c3", "radio: {max: 1}", True),
                                            ("engine: renode, platform: 'stm32:STM32F411CE', uart: usart1", "radio: {max: 1}", False)])
def test_what_the_check_refuses(tmp_path, board, key, ok):
    (tmp_path / "s.yaml").write_text(f"board: {{name: x, {board}}}\nfirmware: x.elf\npower_time: {{{key}}}\nsteps: [{{expect: {{uart: x}}}}]\n")
    assert any("power_time" in p for p in load(tmp_path / "s.yaml")[2]) != ok
