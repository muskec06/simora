import math

import pytest

from simora import gpioparts
from simora.motors import Motor, drive


@pytest.mark.parametrize("high, want", [   # TB6612FNG "H-SW Control Function"
    ({"in1": 1, "in2": 0, "pwm": 1}, (1.0, "forward")),
    ({"in1": 0, "in2": 1, "pwm": 1}, (-1.0, "reverse")),
    ({"in1": 1, "in2": 1, "pwm": 1}, (0.0, "brake")),
    ({"in1": 0, "in2": 0, "pwm": 1}, (0.0, "coast")),
    ({"in1": 1, "in2": 0, "pwm": 0}, (0.0, "brake")),      # PWM low: short brake
    ({"in1": 1, "in2": 0, "pwm": 0.6}, (0.6, "forward")),
])
def test_tb6612_truth_table(high, want):
    assert drive("tb6612", high) == want


@pytest.mark.parametrize("high, want", [   # ST L298 "Bidirectional DC Motor Control"
    ({"in1": 1, "in2": 0, "en": 1}, (1.0, "forward")),
    ({"in1": 1, "in2": 1, "en": 1}, (0.0, "brake")),        # C = D: fast motor stop
    ({"in1": 0, "in2": 0, "en": 1}, (0.0, "brake")),
    ({"in1": 1, "in2": 0, "en": 0}, (0.0, "coast")),        # Ven L: free running stop
    ({"in1": 0, "in2": 1, "en": 0.25}, (-0.25, "reverse")),
])
def test_l298n_truth_table(high, want):
    assert drive("l298n", high) == want


@pytest.mark.parametrize("high, want", [   # TI DRV8833 "H-Bridge Logic", PWM in fast and slow decay
    ({"in1": 0, "in2": 0}, (0.0, "coast")),
    ({"in1": 1, "in2": 1}, (0.0, "brake")),
    ({"in1": 0.7, "in2": 0}, (0.7, "forward")),             # fast decay: PWM on IN1, IN2 low
    ({"in1": 1, "in2": 0.3}, (pytest.approx(0.7), "forward")),   # slow decay: IN1 high, PWM on IN2
])
def test_drv8833_truth_table(high, want):
    assert drive("drv8833", high) == want


def test_speed_follows_a_first_order_step():
    m = Motor({"rpm_max": 200, "tau_ms": 100})
    m.set_drive({"in1": 1, "pwm": 0.5})
    m.step(0.1)   # one time constant: 63 % of the way to 100 rpm
    assert m.rpm == pytest.approx(100 * (1 - math.exp(-1)))
    m.step(1.0)
    assert m.rpm == pytest.approx(100, abs=0.01)
    a = m.angle
    m.step(0.6)   # 100 rpm for 0.6 s: one turn
    assert m.angle - a == pytest.approx(360, abs=0.1)


def test_brake_stops_faster_than_coasting():
    def after(mode_high):
        m = Motor({"rpm_max": 200, "tau_ms": 100, "coast_tau_ms": 500})
        m.set_drive({"in1": 1, "pwm": 1})
        m.step(2)
        m.set_drive(mode_high)
        m.step(0.2)
        return m.rpm, m.mode
    braked, coasted = after({"in1": 1, "in2": 1, "pwm": 1}), after({"pwm": 1})
    assert braked[1] == "brake" and coasted[1] == "coast"
    assert braked[0] == pytest.approx(200 * math.exp(-2), rel=1e-6)
    assert coasted[0] == pytest.approx(200 * math.exp(-0.4), rel=1e-6)


def test_load_slows_the_motor_and_stalls_it_without_turning_it_back():
    m = Motor({"rpm_max": 200, "tau_ms": 10})
    m.set_drive({"in1": 1, "pwm": 1})
    m.load = 0.25
    m.step(1)
    assert m.rpm == pytest.approx(150, abs=0.01)
    m.set_drive({"in1": 1, "pwm": 0.2})   # less drive than load: stalled, not reversed
    m.step(1)
    assert m.rpm == pytest.approx(0, abs=0.01)


def test_motor_part_checks_its_driver_and_pins():
    ok = {"name": "wheel", "type": "motor", "pin": "GPIO6", "pins": {"in1": "GPIO6", "in2": "GPIO7", "pwm": "GPIO2"}}
    assert gpioparts.check(ok) is None
    assert "needs pins" in gpioparts.check(dict(ok, params={"driver": "l298n"}))
    assert "driver" in gpioparts.check(dict(ok, params={"driver": "l9110"}))
    assert "above 0" in gpioparts.check(dict(ok, params={"rpm_max": 0}))


def test_live_session_runs_the_motor_from_its_pins():
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    sent = []
    s.emit = sent.append
    g = {"name": "wheel", "type": "motor", "pin": "GPIO6", "pins": {"in1": "GPIO6", "in2": "GPIO7", "pwm": "GPIO2"},
         "params": {"rpm_max": 200, "tau_ms": 100}}
    s._motors = {"wheel": Motor(gpioparts.params(g))}
    s._motor_pin = {pin: ("wheel", role) for role, pin in g["pins"].items()}
    s._motor_high, s._motor_t, s._motor_sent, s._gpio_out = {"wheel": {}}, {"wheel": 0.0}, {}, {}
    s._part_state("GPIO6", 1.0, level=1)
    s._part_state("GPIO2", 1.0, pwm=(60.0, 1000.0))
    s._motor_states(1.1)   # 0.1 s at 60 %: one time constant toward 120 rpm
    st = sent[-1]["state"]
    assert sent[-1]["t"] == "part" and st["mode"] == "forward" and st["drive_pct"] == 60.0
    assert st["rpm"] == pytest.approx(120 * (1 - math.exp(-1)), abs=0.1)
    s._part_state("GPIO7", 1.2, level=1)   # IN1 = IN2 = H: short brake from 1.2 s
    s._motor_states(1.2)
    assert sent[-1]["state"]["mode"] == "brake"
