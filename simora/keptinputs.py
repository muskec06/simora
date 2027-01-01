# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The inputs a project keeps: the last value or signal of each part's input, as the client's own messages (docs/live-protocol.md).

What a person holds for a moment is no state of the project: buttons, keys, an encoder's turns, a touch, a radio's packet. A session that
starts with kept inputs applies them before the firmware runs; the saved project's scenario (simora/projectzip.py) has them as its first steps."""
import json

from .check import has_supply

MOMENTARY = {"button": None, "encoder": None, "keypad": None, "joystick": "press"}   # type -> the input that is not kept (None: all)
MAX_INPUTS, MAX_TEXT = 200, 3_200_000   # of a project; characters with the recordings


def key(m: dict) -> str:
    """What the message sets: "env.temperature_c", "knob"."""
    if m["t"] == "supply":
        return "supply:"   # no part has a name with a colon
    part = str(m.get("name") if m["t"] == "part" else m.get("part"))
    return f"{part}.{m['input']}" if m.get("input") else part


def checked(inputs) -> list:
    """Kept inputs from a file or a client; ValueError when they are none. Whether a part takes them, the session says."""
    if not isinstance(inputs, list) or len(inputs) > MAX_INPUTS or len(json.dumps(inputs)) > MAX_TEXT:
        raise ValueError(f"the inputs are no list of at most {MAX_INPUTS} messages")
    for m in inputs:
        if isinstance(m, dict) and m.get("t") == "supply" and isinstance(m.get("volts"), (int, float)):
            continue
        name = isinstance(m, dict) and (m.get("name") if m.get("t") == "part" else m.get("part"))
        ok = isinstance(name, str) and isinstance(m.get("input", ""), str) and (
            m["t"] == "signal" and isinstance(m.get("signal"), dict) or
            m["t"] == "part" and isinstance(m.get("value"), (int, float)) or
            m["t"] == "set" and isinstance(m.get("value"), (int, float, str)) and "input" in m)
        if not ok:
            raise ValueError(f"no input that a project keeps: {str(m)[:80]}")
    return inputs


class LiveKept:
    on_keep = None   # called with ("env.temperature_c", message or None) when a kept input changes
    _spec = None     # the client's own words of the signal that is applied now

    def restore(self, inputs: list):
        """Applies a project's inputs before the firmware's first instruction."""
        self.inputs.put(("restore", checked(inputs)))

    def _restore(self, inputs: list):
        r = self.run
        for m in inputs:
            if m["t"] == "supply":
                if has_supply(r.board):   # another board may be chosen now
                    self.supply(m["volts"])
                continue
            name, what = m.get("name") or m.get("part"), m.get("input")
            g = self.gpio.get(name)
            if not g and what not in (r.models[name].spec.get("inputs") or {} if name in r.models else {}):
                continue   # the part is gone, or another one has its name
            try:
                if m["t"] == "signal":
                    self.feed(name, m["signal"], what)
                elif m["t"] == "set":
                    self.set(name, what, m["value"])
                else:
                    self.part(name, m["value"], what)
            except (ValueError, KeyError, TypeError) as ex:   # the part takes other values now: say it, the rest goes on
                self.emit({"t": "error", "vt": round(r.vt, 3), "error": f"kept input {key(m)}: {ex.args[0] if ex.args else ex}"})

    def _kept(self, event: dict):
        """An event of an applied input -> what the project keeps of it."""
        if not self.on_keep or event.get("by"):
            return
        t, value = event["t"], event.get("value")
        if t == "supply":
            m = {"t": "supply", "volts": event["volts"]}
            self.on_keep(key(m), None if event["volts"] == self.vdd else m)
            return
        if event.get("signal"):
            if event.get("part") and self._spec:
                m = {"t": "signal", "part": event["part"], **({"input": event["input"]} if event.get("input") else {}), "signal": self._spec}
                self.on_keep(key(m), m)
        elif t == "input":
            spec = (self.run.models[event["part"]].spec.get("inputs") or {}).get(event["input"], {})
            m = {"t": "set", "part": event["part"], "input": event["input"], "value": value}
            if spec.get("type") not in ("point", "text"):
                self.on_keep(key(m), m if value != "" else None)
        elif t == "part_input":
            g = self.gpio[event["name"]]
            what = event.get("what")
            if g["type"] in MOMENTARY and MOMENTARY[g["type"]] in (None, what):
                return
            m = {"t": "part", "name": event["name"], "value": value}
            if g["type"] in ("joystick", "shift165", "amux16", "amux8"):   # several inputs, each kept
                m["input"] = str(what).lower()
                if m["input"] in ("all", "byte"):   # it sets the others too
                    self.on_keep(event["name"] + ".*", None)
            self.on_keep(key(m), None if self._idle(g, value, m.get("input")) else m)

    @staticmethod
    def _idle(g: dict, value, what) -> bool:
        """The value that every session starts with: nothing to keep."""
        from .gpioparts import IDLE
        start = (g.get("params") or {}).get("initial", IDLE.get(g["type"]))
        return value == start if start is not None else g["type"] == "joystick" and value == 0


def scenario_board(board: dict, inputs: list, recordings: dict) -> list:
    """Puts kept inputs into a scenario's board (bus parts: `set`) and returns its first steps (pins: volts and levels), with the values that
    a session starts parts at. `recordings`: the name in the project of each recording. The rest of the parts (motors,
    tanks, multiplexers) are the page's: a scenario has no such thing."""
    from . import gpioparts, panel
    volts, levels, moved = {}, {}, {}
    parts = {p["name"]: p for p in board.get("parts", [])}

    def value(m):
        s = dict(m["signal"])
        return {**{k: v for k, v in s.items() if k != "csv"}, "file": recordings[s["csv"]]} if "csv" in s else s
    supply = next((m["volts"] for m in inputs if m["t"] == "supply" and has_supply(board)), None)
    for m in inputs:
        if m["t"] == "supply":
            continue
        name = m.get("name") or m.get("part")
        if name in parts:
            parts[name].setdefault("set", {})[m["input"]] = value(m) if m["t"] == "signal" else m["value"]
        else:
            moved[key(m)] = value(m) if m["t"] == "signal" else m["value"]
    for g in board.get("gpio_parts", []):
        if g.get("via"):
            continue
        if g["type"] in gpioparts.IDLE:
            v = moved.get(g["name"], (g.get("params") or {}).get("initial", gpioparts.IDLE[g["type"]]))
            how, v = ("analog", v) if isinstance(v, dict) else gpioparts.to_pin(g, v)
            (volts if how == "analog" else levels)[g["pin"]] = v
        elif g["type"] == "joystick":
            for axis in ("x", "y"):
                volts[g["pins"][axis]] = panel.joystick_volts(panel.params("joystick", g.get("params")), moved.get(f"{g['name']}.{axis}", 0))
            levels[g["pins"]["sw"]] = 1
        elif g["type"] == "encoder":
            levels.update({g["pins"][k]: 1 for k in ("a", "b", "sw")})
    return ([{"supply": supply}] if supply else []) + ([{"analog": volts}] if volts else []) + ([{"drive": levels}] if levels else [])

