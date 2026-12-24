# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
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
    s._motor_high, s._motor_t, s._motor_sent, s._gpio_out, s._tank_pin, s._room_pin = {"wheel": {}}, {"wheel": 0.0}, {}, {}, {}, {}
    s._seg_pin = {}
    s._part_state("GPIO6", 1.0, level=1)
    s._part_state("GPIO2", 1.0, pwm=(60.0, 1000.0))
    s._motor_states(1.1)   # 0.1 s at 60 %: one time constant toward 120 rpm
    st = sent[-1]["state"]
    assert sent[-1]["t"] == "part" and st["mode"] == "forward" and st["drive_pct"] == 60.0
    assert st["rpm"] == pytest.approx(120 * (1 - math.exp(-1)), abs=0.1)
    s._part_state("GPIO7", 1.2, level=1)   # IN1 = IN2 = H: short brake from 1.2 s
    s._motor_states(1.2)
    assert sent[-1]["state"]["mode"] == "brake"


# --- steppers (simora/steppers.py) ---
from simora.steppers import HALF, Stepper   # noqa: E402

COILS = {"a": "in1", "b": "in2", "c": "in3", "d": "in4"}


def _pulses(s, n, pps, t0=0.0, forward=True):
    s.edge(t0, "dir", int(forward))
    for k in range(n):
        t = t0 + 0.001 + k / pps
        s.edge(t, "step", 1)
        s.edge(t + 5e-6, "step", 0)
    return t0 + 0.001 + n / pps


def test_a4988_counts_rising_edges_in_the_dir_sense():
    s = Stepper({"driver": "a4988"})
    t = _pulses(s, 100, 400)
    _pulses(s, 50, 400, t0=t, forward=False)
    assert s.pos == 50 and s.lost == 0 and s.state(t)["angle"] == 90.0


def test_a4988_loses_steps_above_its_pull_in_rate():
    s = Stepper({"driver": "a4988", "max_pps": 500})
    _pulses(s, 100, 1000)   # twice too fast: every other step is lost
    assert s.pos == 50 and s.lost == 50


def _coils(s, t, pattern):
    for coil, role in COILS.items():   # written one pin after another, 1 us apart
        s.edge(t, role, int(coil in pattern))
        t += 1e-6
    s.run_to(t + 1e-3)


def test_uln2003_half_steps_both_ways_and_full_steps():
    s = Stepper({"driver": "uln2003"})
    t = 0.0
    for i in range(16):   # two rounds of the half-step sequence: 16 half steps forward
        _coils(s, t, HALF[i % 8])
        t += 0.002
    assert s.pos == 15 and s.lost == 0   # the first pattern only sets the phase
    for i in (5, 3, 1):   # two coils at a time, backwards: full steps of two half steps
        _coils(s, t, HALF[i])
        t += 0.004
    assert s.pos == 9 and s.lost == 0


def test_uln2003_opposite_coils_and_a_half_turn_jump_are_lost():
    s = Stepper({"driver": "uln2003"})
    _coils(s, 0.0, "a")
    _coils(s, 0.01, "ac")    # A and C pull against each other
    _coils(s, 0.02, "c")     # four half steps from A: no direction
    assert s.pos == 0 and s.lost == 5


def test_uln2003_ignores_patterns_shorter_than_the_settle_time():
    s = Stepper({"driver": "uln2003"})
    _coils(s, 0.0, "ab")
    s.edge(0.01, "in3", 1)   # A B C for 2 us on the way from AB to BC
    s.edge(0.01 + 2e-6, "in1", 0)
    s.run_to(0.02)
    assert s.pos == 2 and s.lost == 0


# --- scenes (simora/scenes.py) ---
from simora.scenes import Tank   # noqa: E402


def test_tank_fills_and_drains_at_the_net_flow_and_reports_overflow():
    t = Tank({"capacity_l": 10, "pump_lpm": 6, "drain_lpm": 6, "initial_pct": 50})
    t.set_pump(1)
    t.drain = 0.5
    t.step(10)   # (6 - 3) / 60 l/s for 10 s: +0.5 l
    assert t.pct == pytest.approx(55) and t.volts() == pytest.approx(3.3 * 0.55)
    t.drain = 0
    t.step(60)   # 4.5 l of room at 0.1 l/s: full after 45 s, 15 s overflowing
    assert t.pct == 100 and t.overflow_s == pytest.approx(15)
    t.set_pump(0)
    t.drain = 1
    t.step(120)  # 10 l at 0.1 l/s: empty after 100 s
    assert t.pct == 0 and t.dry_s == pytest.approx(20)


def test_tank_pump_on_an_active_low_relay_and_pwm():
    t = Tank({"active": "low"})
    t.set_pump(0)
    assert t.pump == 1
    t = Tank({})
    t.set_pump(0.25)   # PWM: a quarter of the pump's flow
    assert t.pump == 0.25


def test_room_heats_toward_its_rise_and_the_fan_pulls_it_to_ambient_faster():
    from simora.scenes import Room
    r = Room({"ambient_c": 20, "rise_c": 15, "tau_s": 30, "fan_gain": 3})
    r.set("heater", 1)
    r.step(30)   # one time constant toward 35 C
    assert r.temp == pytest.approx(35 - 15 * math.exp(-1))
    r.step(1000)
    assert r.temp == pytest.approx(35)
    r.set("heater", 0)
    r.set("fan", 1)
    r.step(7.5)  # the fan: time constant 30 / 4 s, toward 20 C
    assert r.temp == pytest.approx(20 + 15 * math.exp(-1))
    r.set("heater", 1)
    r.step(1000)  # heater and fan: 20 + 15 / 4
    assert r.temp == pytest.approx(23.75)


# --- panel parts (simora/panel.py) ---
from simora import panel   # noqa: E402


def test_encoder_detents_are_full_quadrature_cycles_a_leading_clockwise():
    assert panel.encoder_steps(1) == [(0, 1), (0, 0), (1, 0), (1, 1)]
    assert panel.encoder_steps(-2) == [(1, 0), (0, 0), (0, 1), (1, 1)] * 2
    for seq in (panel.encoder_steps(3), panel.encoder_steps(-3)):   # Gray code: one line changes at a time
        prev = (1, 1)
        for ab in seq:
            assert (ab[0] != prev[0]) + (ab[1] != prev[1]) == 1
            prev = ab


def test_sevenseg_reads_digits_for_cathode_and_anode():
    font = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]   # bit 0 = a
    for d, bits in enumerate(font):
        levels = {s: bits >> i & 1 for i, s in enumerate("abcdefg")}
        assert panel.sevenseg_state({"common": "cathode"}, levels)["char"] == str(d)
        inverted = {s: 1 - v for s, v in levels.items()} | {"dp": 0}
        st = panel.sevenseg_state({"common": "anode"}, inverted)
        assert st["char"] == str(d) and st["dp"]
    assert panel.sevenseg_state({"common": "cathode"}, {"a": 1, "d": 1})["char"] == "?"


def test_joystick_and_ntc_voltages():
    assert panel.joystick_volts({"vref": 3.3}, 0) == 1.65
    assert panel.joystick_volts({"vref": 3.3}, -1) == 0 and panel.joystick_volts({"vref": 3.3}, 2) == 3.3
    ntc = {"name": "probe", "type": "ntc", "pin": "GPIO3"}
    assert gpioparts.to_pin(ntc, 25) == ("analog", 1.65)   # R = r25: half way
    how, v = gpioparts.to_pin(ntc, 50)   # R(50 C) = 10k exp(3950 (1/323.15 - 1/298.15)) = 3.588 k
    assert v == pytest.approx(3.3 * 10 / 13.588, abs=1e-3)


def test_fan_speed_is_its_pwm_share_and_it_coasts_when_off():
    assert drive("fan", {"pwm": 0.4}) == (0.4, "forward") and drive("fan", {}) == (0.0, "coast")
    m = Motor({"driver": "fan", "rpm_max": 3000, "tau_ms": 1000, "coast_tau_ms": 3000})
    m.set_drive({"pwm": 0.5})
    m.step(10)
    assert m.rpm == pytest.approx(1500, abs=0.1)
    m.set_drive({"pwm": 0})
    m.step(3)    # one coasting time constant
    assert m.rpm == pytest.approx(1500 * math.exp(-1), abs=0.1)
    assert gpioparts.check({"name": "cooler", "type": "fan", "pin": "GPIO2", "params": {"tau_ms": 0}})


class _TimedEngine:   # records drive(..., at=) like QEMU's timed inputs
    schedules_inputs = True

    def __init__(self, clock):
        self.clock, self.sent = clock, []

    def drive(self, pin, level, at=None):
        self.sent.append((pin, level, at))


def _bare_session():
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    s.emit = lambda m: None
    return s


def test_encoder_turn_is_scheduled_on_qemu_after_its_own_clock_one_line_at_a_time():
    s = _bare_session()
    r = type("R", (), {"vt": 1.0, "engine": _TimedEngine(clock=1.03)})()
    g = {"pins": {"a": "GPIO2", "b": "GPIO3"}}
    last = s._schedule_turn(r, g, 1, 0)
    sent = r.engine.sent
    assert [(p, v) for p, v, _ in sent] == [("GPIO2", 0), ("GPIO3", 0), ("GPIO2", 1), ("GPIO3", 1)]
    assert sent[0][2] > 1.03 and all(b[2] - a[2] == pytest.approx(0.002) for a, b in zip(sent, sent[1:]))
    s._schedule_turn(r, g, -1, last)   # a second turn queues after the first
    assert r.engine.sent[4][2] > last and r.engine.sent[4][:2] == ("GPIO3", 0)


def test_fan_tach_gives_two_pulses_a_turn_ahead_of_qemus_clock():
    s = _bare_session()
    m = Motor({"driver": "fan"})
    m.rpm = 1500.0
    s._motors = {"cooler": m}
    s._tach = {"cooler": {"pin": "GPIO0", "next": None, "level": 1}}
    r = type("R", (), {"vt": 2.0, "engine": _TimedEngine(clock=2.2)})()
    s._schedule_tach(r)
    sent = r.engine.sent
    assert sent[0][2] > 2.2 and sent[-1][2] < 2.2 + s.TACH_AHEAD_S
    gaps = [b[2] - a[2] for a, b in zip(sent, sent[1:])]
    assert all(gp == pytest.approx(60 / (1500 * 4)) for gp in gaps)   # 1500 rpm: 100 edges a second
    assert [v for _, v, _ in sent[:4]] == [0, 1, 0, 1]
    n = len(sent)
    s._schedule_tach(r)   # the same clock: nothing new until time moves on
    assert len(r.engine.sent) == n


def test_fan_tach_on_an_engine_that_makes_the_wave_itself():
    """Renode (PinParts.cs Square): told the half period only when the speed changes, 0 when the fan stands."""
    s, told = _bare_session(), []
    m = Motor({"driver": "fan"})
    s._motors, s._tach = {"cooler": m}, {"cooler": {"pin": "PB12", "next": None, "level": 1}}
    r = type("R", (), {"vt": 2.0, "engine": type("E", (), {"square": lambda _, pin, half: told.append((pin, half))})()})()
    for rpm in (0.0, 1500.0, 1500.5, 750.0, 0.0):
        m.rpm = rpm
        s._schedule_tach(r)
    assert told == [("PB12", pytest.approx(60 / (1500 * 4))), ("PB12", pytest.approx(60 / (750 * 4))), ("PB12", 0.0)]
