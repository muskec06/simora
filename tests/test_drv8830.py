# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""DRV8830 model against the data sheet's voltage table, bridge logic, current limit and fault rules."""
import pytest

from simora import model

FWD, REV, BRAKE, COAST = 1, 2, 3, 0


class Chip:
    def __init__(self, **inputs):
        self.m = model.load("drv8830")
        for k, v in inputs.items():
            self.m.set_input(k, v)

    def ctl(self, vset, bits):
        self.m.i2c_write(bytes([0, vset << 2 | bits]))

    def run(self, s):
        self.m.now += s
        return self.m.motor_state()

    def fault(self):
        self.m.i2c_write(b"\x01")
        return self.m.i2c_read(1)[0]

    def clear(self):
        self.m.i2c_write(b"\x01\x80")


@pytest.mark.parametrize("vset, volts", [(0x06, 0.48), (0x10, 1.29), (0x20, 2.57), (0x25, 2.97), (0x3F, 5.06)])
def test_speed_follows_the_voltage_table(vset, volts):
    c = Chip(vcc=6)
    c.ctl(vset, FWD)
    assert c.run(2)["rpm"] == pytest.approx(200 * volts / 5, rel=0.012)
    c.ctl(vset, REV)
    assert c.run(2)["rpm"] == pytest.approx(-200 * volts / 5, rel=0.012)


def test_regulation_holds_the_speed_until_the_supply_is_too_low():
    c = Chip(vcc=5)
    c.ctl(0x25, FWD)
    rpm = c.run(2)["rpm"]
    c.m.set_input("vcc", 3.3)
    assert c.run(2)["rpm"] == pytest.approx(rpm, abs=0.2)
    c.m.set_input("vcc", 2.6)
    assert c.run(2)["rpm"] == pytest.approx(200 * 2.6 / 5, rel=0.01)


def test_brake_stops_faster_than_coast_and_reserved_codes_do_nothing():
    left = []
    for bits in (BRAKE, COAST):
        c = Chip()
        c.ctl(0x25, FWD)
        c.run(2)
        c.ctl(0x25, bits)
        left.append(c.run(0.2)["rpm"])
    assert left[0] < 20 < 70 < left[1]
    c.ctl(5, FWD)
    assert c.run(3)["rpm"] == pytest.approx(0, abs=0.5)


def test_stall_faults_after_275_ms_and_the_motor_stays_driven():
    c = Chip(load=1)
    c.ctl(0x3F, FWD)                      # 5 V over 5 ohms is 1 A, the limit 0.2 V / 0.22 ohm = 0.91 A
    assert c.run(0.27)["amps"] == pytest.approx(0.2 / 0.22, abs=0.01)
    assert c.fault() == 0 and c.m.lines["faultn"] == 1
    c.run(0.02)
    assert c.fault() == 0x11 and c.m.lines["faultn"] == 0 and c.m.motor.mode == "forward"
    c.clear()
    assert c.fault() == 0
    c.run(0.29)
    assert c.fault() == 0x11              # it lasts: again after 275 ms
    c.ctl(0x3F, COAST)
    assert c.fault() == 0 and c.m.lines["faultn"] == 1


def test_a_normal_start_does_not_fault():
    c = Chip()
    c.ctl(0x3F, FWD)
    assert max(c.run(0.005)["amps"] for _ in range(20)) > 0.6
    c.run(1)
    assert c.fault() == 0


def test_a_short_latches_heat_and_low_supply_recover():
    c = Chip()
    c.ctl(0x25, FWD)
    c.run(1)
    c.m.set_input("short", 1)
    assert c.fault() == 0x03 and c.run(0.1)["mode"] == "coast"
    c.m.set_input("short", 0)
    assert c.run(1)["mode"] == "coast" and c.fault() == 0x03
    c.clear()
    assert c.run(1)["mode"] == "forward" and c.fault() == 0
    for name, on, off, bit in (("hot", 1, 0, 0x08), ("vcc", 2.4, 5, 0x04)):
        c.m.set_input(name, on)
        assert c.run(0.1)["mode"] == "coast"
        c.m.set_input(name, off)
        assert c.run(0.1)["mode"] == "forward" and c.fault() == bit | 1
        c.clear()
        assert c.fault() == 0


def test_registers_read_back_and_undefined_fault_writes_do_nothing():
    c = Chip()
    c.ctl(0x25, REV)
    c.m.i2c_write(b"\x01\x1f")
    c.m.i2c_write(b"\x00")
    assert c.m.i2c_read(2) == bytes([0x25 << 2 | REV, 0])


def test_scenario_expectation_and_live_state_read_the_same_motor():
    import threading
    from types import SimpleNamespace

    from simora.livestate import LiveChanges
    from simora.runexpect import Expectations
    c = Chip()
    c.ctl(0x25, REV)
    c.m.now = 2
    run = SimpleNamespace(models={"drive": c.m}, parts={"drive": SimpleNamespace(lock=threading.Lock())}, vt=2.0)
    ok, seen = Expectations._expect(run, {"motor": {"device": "drive", "rpm": [-121, -117], "mode": "reverse"}}, 0, 0)
    assert ok and "reverse" in seen["line"]
    assert not Expectations._expect(run, {"motor": {"device": "drive", "rpm": [117, 121]}}, 0, 0)[0]
    assert not Expectations._expect(run, {"motor": {"device": "drive", "mode": "coast"}}, 0, 0)[0]
    out = []
    live = SimpleNamespace(_motors={"drive": c.m.motor}, _chip_motors={"drive": c.m}, _motor_sent={}, _motor_t={}, run=run,
                           emit=out.append)
    c.m.now = 4
    LiveChanges._motor_states(live, 4.0)
    assert out[0]["state"]["rpm"] == pytest.approx(-118.8, abs=1) and out[0]["state"]["fault"] == 0
