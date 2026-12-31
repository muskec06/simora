# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Average current and battery life of a run (phase 28/02): an estimate from data sheets, never a measurement.

    chip      seconds in each state (simora/powertime.py) times the state's typical current (chipdata/currents.yaml)
    radio     seconds the network was on times what the receiver takes above an idle CPU; sending takes more and is not seen
    parts     each model says what its present state draws (`RegisterDevice.draws`) with the currents of its data sheet (`current:` in models/*.yaml)

What nobody gave a number for is listed as not known and counts as nothing. No regulator, board leakage, peaks, voltage drop, ageing or temperature.
"""
import re
from functools import lru_cache
from pathlib import Path

import yaml

TABLE = Path(__file__).resolve().parent / "chipdata" / "currents.yaml"
LEAST_SHARE = 0.005   # an unknown state shorter than this part of the time does not spoil the estimate


@lru_cache
def table() -> dict:
    return yaml.safe_load(TABLE.read_text())


def chip_of(board: dict) -> str | None:
    """The table's entry of a scenario's board: esp32c3, stm32f411; None: no data sheet read for it."""
    text = f"{board.get('machine', '')} {board.get('platform', '')}".lower()
    found = [name for name in table() if re.search(rf"(?<![a-z0-9]){name}(?![0-9]{{3}})", text)]
    return max(found, key=len, default=None)


def currents(chip: str, mhz: float | None = None) -> dict:
    """{"run", "idle", "light", "deep", "radio"} in mA (None: not known), and "mhz": the line of the table that was taken."""
    c = table()[chip]
    mhz = mhz or c["mhz"]
    line = next((x for x in c["run_idle"] if x[0] >= mhz - 0.5), c["run_idle"][-1])
    return {"run": line[1], "idle": line[2], **{k: c[k][0] if k in c else None for k in ("light", "deep", "radio")}, "mhz": line[0]}


def chip_shares(chip: str, t: dict, mhz: float | None = None) -> tuple[dict, list]:
    """({"chip run": mean mA, ...}, what is not known) of seconds by state."""
    ma, total = currents(chip, mhz), sum(t[k] for k in ("run", "idle", "light", "deep"))
    shares, unknown = {}, []
    for state in ("run", "idle", "light", "deep"):
        if ma[state] is not None:
            shares[f"chip {state}"] = ma[state] * t[state] / total
        elif t[state] > LEAST_SHARE * total:
            unknown.append(f"chip {state}")
    if radio := min(t.get("radio", 0.0), t["run"] + t["idle"]):
        shares["radio"] = (ma["radio"] - ma["idle"]) * radio / total
    return shares, unknown


def estimate(shares: dict, unknown: list, mah: float | None = None) -> dict:
    mean = sum(shares.values())
    out = {"average_ma": float(f"{mean:.4g}"),
           "shares": [{"what": k, "ma": float(f"{v:.4g}"), "percent": round(100 * v / mean, 1)}
                      for k, v in sorted(shares.items(), key=lambda kv: -kv[1]) if v > 0]}
    if mah:
        out["days"] = float(f"{mah / mean / 24:.4g}")
    return {**out, **({"not_known": unknown} if unknown else {})}


def judge(want: dict, e: dict) -> str:
    """The scenario's `battery` against the estimate: "" or what is wrong, with what costs most."""
    wrong = []
    if any(u.startswith("chip ") for u in e.get("not_known", ())):
        return f"the data sheet gives no current for {', '.join(e['not_known'])}: no estimate"
    if (days := want.get("days")) and e["days"] < days:
        wrong.append(f"a battery of {want['mah']:g} mAh lasts {e['days']:g} days, the scenario asks for {days:g}")
    lim = want.get("average_ma", {})
    if e["average_ma"] > lim.get("max", float("inf")) or e["average_ma"] < lim.get("min", 0):
        wrong.append(f"the average is {e['average_ma']:g} mA, the scenario asks for {' to '.join(f'{lim[k]:g}' if k in lim else '...' for k in ('min', 'max'))}")
    if not wrong:
        return ""
    top = e["shares"][0]
    return f"{'; '.join(wrong)}. Most goes to {top['what']}: {top['ma']:g} mA, {top['percent']:g} %"


class Battery:
    """The estimate of one run, from `from` on (the start of the firmware is no part of its rhythm)."""

    def __init__(self, want: dict, board: dict, since: float = 0.0):
        self.want, self.chip, self.since = want, chip_of(board), since
        self.mhz = want.get("mhz") or (board.get("systick_hz", 0) / 1e6 or None)
        self.start = None   # (virtual s, chip seconds, charge of the parts) when the estimate began

    def attach(self, models: dict):
        for m in models.values():
            m.used = m.used if m.used is not None else {}

    def _parts(self, models: dict) -> dict:
        return {(name, state): uas for name, m in models.items() for state, uas in (m.used or {}).items()}

    def slice(self, power, engine, models: dict, vt: float):
        """After a slice, when the models know its end."""
        if self.start is None and vt >= self.since:
            self.start = (vt, power.summary(engine, vt) or {}, self._parts(models)) if self.since else (0.0, {}, {})

    def report(self, power, engine, models: dict, vt: float) -> dict | None:
        """None: the run ended before `from`, or the engine does not tell the chip's states."""
        t = power.summary(engine, vt)
        if self.start is None or not t or vt <= self.start[0]:
            return None
        t0, chip0, parts0 = self.start
        if self.mhz is None and (clock := getattr(engine, "stm32_clock", lambda: None)()):   # what the firmware set
            self.mhz = clock["core_hz"] / 1e6
        shares, unknown = chip_shares(self.chip, {k: max(0.0, v - chip0.get(k, 0.0)) for k, v in t.items()}, self.mhz)
        for (name, state), uas in self._parts(models).items():
            if uas is None:
                unknown.append(f"{name} {state}".strip())
            else:
                shares[f"{name} {state}"] = (uas - (parts0.get((name, state)) or 0.0)) / 1000 / (vt - t0)
        return {**estimate(shares, unknown, self.want.get("mah")), "from_s": round(t0, 3), "chip": self.chip,
                "chip_mhz": currents(self.chip, self.mhz)["mhz"], "source": table()[self.chip]["source"]}
