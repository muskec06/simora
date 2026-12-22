# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Small physical scenes the firmware controls (Simora plan S3-04, motor parts step 3): no electrics.

tank  A water tank with a pump the firmware switches (a relay or MOSFET on the PUMP pin; PWM runs it at that
      share of its flow) and a drain the user opens (0..1 of drain_lpm). A level transmitter gives
      vref x level on the LEVEL pin (an ADC input): 0 V empty, vref full. The volume moves by
      (pump x pump_lpm - drain x drain_lpm) / 60 litres a second and stays between empty and full; time spent
      full with the pump on is overflow. capacity_l, pump_lpm and drain_lpm are placeholders the user sets
      from their tank and pump.
room  A room or box with a heater and a fan the firmware switches (relays, MOSFETs; PWM runs them at that
      share), and a temperature sensor part already on the board (sensor: its name; empty: the first part
      with a temperature_c input), whose reading the room sets. First order: the temperature moves toward
      ambient + heater x rise_c / (1 + fan x fan_gain) with time constant tau_s / (1 + fan x fan_gain): the
      heater's steady rise over ambient is rise_c, the fan carries heat out fan_gain times faster. The user
      sets the ambient temperature. rise_c, tau_s and fan_gain are placeholders for the user's room.
"""
import math

KINDS = {"tank": {"pump": "out", "level": "adc"}, "room": {"heater": "out", "fan": "out"}}
DEFAULTS = {"tank": {"capacity_l": 10.0, "pump_lpm": 6.0, "drain_lpm": 6.0, "initial_pct": 50.0, "vref": 3.3,
                     "active": "high"},
            "room": {"ambient_c": 20.0, "rise_c": 15.0, "tau_s": 30.0, "fan_gain": 3.0, "sensor": "",
                     "active": "high"}}


def params(kind: str, p: dict | None) -> dict:
    return {**DEFAULTS[kind], **(p or {})}


def check(kind: str, p: dict) -> str | None:
    if kind == "tank":
        if not (p["capacity_l"] > 0 and p["pump_lpm"] >= 0 and p["drain_lpm"] >= 0 and p["vref"] > 0):
            return "capacity_l and vref must be above 0, pump_lpm and drain_lpm not below 0"
        if not 0 <= p["initial_pct"] <= 100:
            return "initial_pct must be 0..100"
        if p["active"] not in ("low", "high"):
            return "active must be low or high"
    if kind == "room":
        if not (p["tau_s"] > 0 and p["rise_c"] >= 0 and p["fan_gain"] >= 0):
            return "tau_s must be above 0, rise_c and fan_gain not below 0"
        if p["active"] not in ("low", "high"):
            return "active must be low or high"
    return None


class Room:
    def __init__(self, p: dict):
        self.p = params("room", p)
        self.ambient = float(self.p["ambient_c"])
        self.temp = float(self.p.get("initial_c", self.ambient))
        self.heater = self.fan = 0.0   # shares of full power, 0..1

    def set(self, role: str, high: float):
        """role heater or fan; high: share of time its pin is high (a level, or PWM duty / 100)."""
        v = high if self.p["active"] == "high" else 1 - high
        setattr(self, role, max(0.0, min(1.0, v)))

    def step(self, dt: float):
        """Exact for a constant heater and fan over dt."""
        if dt <= 0:
            return
        k = 1 + self.fan * self.p["fan_gain"]
        target = self.ambient + self.heater * self.p["rise_c"] / k
        self.temp = target + (self.temp - target) * math.exp(-dt * k / self.p["tau_s"])

    def state(self) -> dict:
        return {"temperature_c": round(self.temp, 2), "ambient_c": self.ambient, "heater": round(self.heater, 3),
                "fan": round(self.fan, 3)}


class Tank:
    def __init__(self, p: dict):
        self.p = params("tank", p)
        self.litres = self.p["capacity_l"] * self.p["initial_pct"] / 100
        self.pump = 0.0       # share of the pump's flow, 0..1 (a level, or PWM duty)
        self.drain = 0.0      # the user's valve, 0..1
        self.overflow_s = 0.0
        self.dry_s = 0.0      # time empty with the pump off and the drain open

    def set_pump(self, high: float):
        """high: share of time the PUMP pin is high (0 or 1 for a level, duty / 100 for PWM)."""
        self.pump = high if self.p["active"] == "high" else 1 - high

    def step(self, dt: float):
        if dt <= 0:
            return
        cap = self.p["capacity_l"]
        rate = (self.pump * self.p["pump_lpm"] - self.drain * self.p["drain_lpm"]) / 60   # litres a second
        v = self.litres + rate * dt
        if v > cap:
            self.overflow_s += (v - cap) / rate if rate > 0 else 0
            v = cap
        elif v < 0:
            self.dry_s += -v / -rate if rate < 0 else 0
            v = 0.0
        self.litres = v

    @property
    def pct(self) -> float:
        return self.litres / self.p["capacity_l"] * 100

    def volts(self) -> float:
        return round(self.p["vref"] * self.litres / self.p["capacity_l"], 4)

    def state(self) -> dict:
        return {"level_pct": round(self.pct, 1), "litres": round(self.litres, 2), "pump": round(self.pump, 3),
                "drain": self.drain, "overflow_s": round(self.overflow_s, 2), "dry_s": round(self.dry_s, 2)}
