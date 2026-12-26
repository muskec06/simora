# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How long the chip ran, idled and slept in a run (phase 28/01), for the battery estimate.

    run      the CPU executed instructions
    idle     it waited for an interrupt (WFI, waiti) with its clocks on
    light    light sleep of the ESP32 family, STOP of an STM32, WFI with the crystal off on the nRF52840
    deep     deep sleep, STANDBY, System OFF

Renode tells idle, light and deep (engines/PowerTime.cs), QEMU all four and the time its network was switched on, which stands for the radio
(qemu-patches/0028). esp-emulator tells nothing, so its report has no such entry. `run` is an upper bound: code runs slower here than on the
chip, up to 8 times on the ESP32 family (docs/limits.md, "CPU speed").
"""
STATES = ("run", "idle", "light", "deep")


class PowerTime:
    """The sums of a run; an engine that starts again (power cut, wake) counts from zero, so its part is added when it goes."""

    def __init__(self):
        self.before = {}

    def engine_ends(self, engine):
        """Before an engine is closed: what it counted stays."""
        self.before = self._with(engine)

    def _with(self, engine) -> dict:
        now = engine.power_time() if hasattr(engine, "power_time") else None
        return {k: self.before.get(k, 0.0) + (now or {}).get(k, 0.0) for k in {**self.before, **(now or {})}}

    def summary(self, engine, vt: float) -> dict | None:
        """{"run", "idle", "light", "deep"} in seconds, their sum is `vt`; "radio" where the engine has one. None: not known."""
        t = self._with(engine)
        if not t or vt <= 0:
            return None
        out = {k: t.get(k, 0.0) for k in STATES[1:]}
        out = {"run": max(0.0, vt - sum(out.values())), **out}
        return {k: round(v, 6) for k, v in {**out, **({"radio": t["radio"]} if "radio" in t else {})}.items()}


def judge(want: dict, t: dict | None, vt: float) -> str:
    """The scenario's `power_time` ({state: {min, max}} in percent of the run) against the measured seconds: "" or what is wrong."""
    if not t:
        return "the engine did not tell how long the chip slept"
    wrong = []
    for state, lim in want.items():
        share = 100 * t.get(state, 0.0) / vt
        if share < lim.get("min", 0) or share > lim.get("max", 100):
            asked = " and ".join(f"at {'least' if k == 'min' else 'most'} {lim[k]:g} %" for k in ("min", "max") if k in lim)
            wrong.append(f"{state} {share:.1f} % of the run, the scenario asks for {asked}")
    return "; ".join(wrong)
