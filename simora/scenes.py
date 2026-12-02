"""Small physical scenes the firmware controls (Simora plan S3-04, motor parts step 3): no electrics.

tank  A water tank with a pump the firmware switches (a relay or MOSFET on the PUMP pin; PWM runs it at that
      share of its flow) and a drain the user opens (0..1 of drain_lpm). A level transmitter gives
      vref x level on the LEVEL pin (an ADC input): 0 V empty, vref full. The volume moves by
      (pump x pump_lpm - drain x drain_lpm) / 60 litres a second and stays between empty and full; time spent
      full with the pump on is overflow. capacity_l, pump_lpm and drain_lpm are placeholders the user sets
      from their tank and pump.
"""

KINDS = {"tank": {"pump": "out", "level": "adc"}}
DEFAULTS = {"tank": {"capacity_l": 10.0, "pump_lpm": 6.0, "drain_lpm": 6.0, "initial_pct": 50.0, "vref": 3.3,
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
    return None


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
