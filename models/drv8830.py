# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""DRV8830 behaviour (TI SLVSAB2G) driving Simora's motor (simora/motors.py).

CONTROL: VSET[5:0] in bits 7..2, IN2, IN1; 00 coast (sleep), 10 reverse, 01 forward, 11 brake. The output voltage is
4 x 1.285 V x VSET / 64: that is table 1 (06h = 0.48 V, 3Fh = 5.06 V); the formula printed below the table says VSET + 1
and does not give the table's values. VSET 0..5 are reserved: 0 V here. The output cannot exceed the supply.

Motor: back-EMF = volts x rpm / rpm_max, current = (output - back-EMF) / ohm. Above 0.2 V / sense_ohm the driver lowers
the output until the current is the limit (7.3.3). 275 ms of that without a break set FAULT and ILIMIT; the motor goes on.
IN1 = IN2 (both ways) or CLEAR ends that fault. A short sets FAULT and OCP and holds the bridge off until CLEAR; heat and
low supply hold it off while they last (table 2), their bits stay until CLEAR. FAULTn is low while FAULT is set.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402
from simora.motors import Motor  # noqa: E402

CONTROL, FAULT = 0, 1
CLEAR, ILIMIT, OTS, UVLO, OCP, ANY = 0x80, 0x10, 0x08, 0x04, 0x02, 0x01
VREF, V_ILIM, T_ILIM, T_RAMP, V_UVLO, V_UVLO_RISE = 1.285, 0.2, 0.275, 0.012, 2.47, 2.575
STEP = 0.001
MODES = {0: "coast", 1: "forward", 2: "reverse", 3: "brake"}


class Drv8830(RegisterDevice):
    DEFAULTS = {"load": 0.0, "vcc": 5.0, "short": 0.0, "hot": 0.0}

    def on_reset(self):
        m = self.spec["motor"]
        self.motor = Motor({"rpm_max": m["rpm"], "tau_ms": m["tau_ms"], "coast_tau_ms": m["coast_tau_ms"]})
        self.at = self.now          # virtual time the motor has reached
        self.duty = 0.0
        self.limited = 0.0          # seconds the current limit has lasted
        self.current = 0.0          # A, the average through the winding
        self.low = False            # below the undervoltage threshold (with its hysteresis)
        self.set_line("faultn", 1)

    def on_input(self, name: str, value):
        self.advance()
        self.motor.load = self.current_inputs()["load"]
        self.conditions()

    def on_read(self, addr: int) -> int:
        self.advance()
        return super().on_read(addr)

    def on_write(self, addr: int, value: int):
        if addr == CONTROL:
            new, self.regs[CONTROL] = value, self.control
            self.advance()
            was, self.regs[CONTROL], self.control = self.control & 3, new, new
            if new & 3 in (0, 3):
                self.limited = 0.0
                self.unfault(ILIMIT)
            elif was in (0, 3):
                self.duty = 0.0     # 7.4.1: from standby or brake the PWM starts at zero
        else:
            self.regs[FAULT] = self.faults
            self.advance()
            if value & CLEAR:
                self.limited = 0.0
                self.faults = 0
        self.conditions()

    control = faults = 0            # the registers as the chip holds them: a write goes through on_write first

    def unfault(self, bit: int):
        self.faults &= ~(bit | ANY)
        self.faults |= ANY if self.faults else 0

    def conditions(self):
        """Faults that follow from the inputs at once, and the registers and line that show them."""
        i = self.current_inputs()
        self.low = i["vcc"] < (V_UVLO_RISE if self.low else V_UVLO)
        for on, bit in ((self.low, UVLO), (i["hot"] >= 0.5, OTS), (i["short"] >= 0.5 and self.control & 3, OCP)):
            if on:
                self.faults |= bit | ANY
        self.regs[FAULT] = self.faults
        self.set_line("faultn", not self.faults)

    def bridge_off(self) -> bool:
        return self.low or self.current_inputs()["hot"] >= 0.5 or bool(self.faults & OCP)

    def tick(self):
        self.advance()

    def advance(self):
        """Runs the bridge and the motor up to now in steps of 1 ms."""
        while self.at < self.now - 1e-9:
            dt = min(STEP, self.now - self.at)
            self.at += dt
            self.step(dt)

    def step(self, dt: float):
        m, p, i = self.motor, self.spec["motor"], self.current_inputs()
        mode = MODES[self.control & 3]
        emf = p["volts"] * m.rpm / p["rpm"]
        if self.bridge_off() or mode == "coast":
            m.drive, m.mode, self.current, self.duty, self.limited = 0.0, "coast", 0.0, 0.0, 0.0
        elif mode == "brake":
            m.drive, m.mode, self.current, self.duty, self.limited = 0.0, "brake", -emf / p["ohm"], 0.0, 0.0
        else:
            sign = 1 if mode == "forward" else -1
            vset = self.control >> 2
            volts = min(4 * VREF * vset / 64 if vset > 5 else 0.0, i["vcc"])
            self.duty = min(self.duty + dt / T_RAMP, volts / i["vcc"])
            out = sign * self.duty * i["vcc"]
            limit = V_ILIM / p["sense_ohm"]
            current = (out - emf) / p["ohm"]
            over = abs(current) > limit
            if over:
                current = limit if current > 0 else -limit
                out = emf + current * p["ohm"]
            self.limited = self.limited + dt if over else 0.0
            if self.limited >= T_ILIM - 1e-9 and not self.faults & ILIMIT:
                self.faults |= ILIMIT | ANY
                self.conditions()
            m.drive, m.mode, self.current = out / p["volts"], mode, current
        m.step(dt)

    def motor_state(self) -> dict:
        self.advance()
        return {**self.motor.state(), "amps": round(self.current, 2), "fault": self.faults}
