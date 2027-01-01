# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Evaluations of the workbench assistant (S3-06): the same request to several models, each graded by
the simulator, not by reading the answer.

A task (simora/evals/<id>.yaml) has the user's request, a board, and checks that drive the model's running
session after it has finished: parts by type or sensor model (never by the names the model chose), inputs,
waits, output levels and serial lines. Every task also carries a reference app that must pass and a broken
app that must fail (`simora eval --selftest`), so a check that cannot fail is caught without any model.

Results: <out>/results.json and one transcript per (model, task); the workbench's Evaluations view reads
the JSON. Costs use the list prices in agent.MODELS.
"""
import asyncio
import json
import re
import time
from pathlib import Path

import yaml

TASKS = Path(__file__).parent / "evals"


def load_tasks(ids=None) -> list:
    tasks = [yaml.safe_load(p.read_text()) | {"id": p.stem} for p in sorted(TASKS.glob("*.yaml"))]
    ids = set(ids or ())
    return [t for t in tasks if not ids or t["id"] in ids or t.get("level", "basic") in ids]


class Check:
    """Runs a task's checks on a bench whose session the model left running."""

    def __init__(self, bench, parts: list, app: str = "", size: list | None = None):
        self.bench, self.parts, self.app, self.size, self.log = bench, parts, app, size or [], []
        self.mark = 0

    @property
    def sess(self):
        return self.bench.sess

    def _serial(self, since_mark=True):
        lines = [line for _, line in self.sess.run.uart]
        return lines[self.mark:] if since_mark else lines

    def find(self, sel: dict) -> list:
        """Part names matching {type: ..} (gpio parts, the board's own last) or {model: ..} (sensors); with
        name: <regex> only the parts whose name matches (a task that asks for the names)."""
        if "name" in sel:
            rx = re.compile(sel["name"], re.I)
            return [n for n in self.find({k: v for k, v in sel.items() if k != "name"}) if rx.search(n)]
        if "type" in sel:   # the model's own parts; the board's (its LED, its KEY) only when it added none
            gs = [g for g in self.sess.gpio.values() if g["type"] == sel["type"]]
            mine = {p.get("name") for p in self.parts}   # the session drops the wiring's "onboard" flag
            own = [g["name"] for g in gs if g["name"] in mine]
            return own or [g["name"] for g in gs]
        models = sel["model"] if isinstance(sel["model"], list) else [sel["model"]]   # a list: any of them
        return [p["name"] for p in self.sess.hello()["parts"] if p["model"] in models]

    def on(self, name: str):
        from .gpioparts import from_pin
        g = self.sess.gpio[name]
        if g.get("via"):   # on an I/O expander's pin: the state the session read from the chip model
            st = self.sess._via_sent.get(name)
            return None if not st or st.get("driven") is False else st.get("on")
        level = self.sess.run.pin_level.get(g["pin"])
        return None if level is None else from_pin(g, level).get("on")

    async def wait(self, s: float):
        await self.bench.wait_vt(float(s))

    @staticmethod
    def what(sel: dict) -> str:
        m = sel.get("type") or sel.get("model")
        return " or ".join(m) if isinstance(m, list) else m

    @staticmethod
    def word(state) -> str:
        return {True: "on", False: "off", None: "not driven"}[state]

    async def step(self, c: dict) -> tuple:
        if not self.sess or not self.bench.thread.is_alive():
            return False, "no session running"
        if "wait" in c:   # mark: true -> later serial checks read only what comes after the wait (settled output)
            await self.wait(c["wait"])
            if c.get("mark"):
                self.mark = len(self.sess.run.uart)
            return True, f"ran {c['wait']} s"
        if "ram_max" in c:   # {ram_max: bytes}: the build's static RAM (PlatformIO's RAM line) at or under it
            m = next((re.search(r"used (\d+) bytes", x) for x in self.size if x.lstrip().startswith("RAM")), None)
            if not m:
                return False, "the build reported no RAM figure"
            used = int(m.group(1))
            return used <= int(c["ram_max"]), f"RAM {used} bytes, limit {c['ram_max']}"
        if "app_lacks" in c:   # {app_lacks: regex}: the app's source must not use it (a library the task rules out)
            hit = re.search(c["app_lacks"], self.app or "")
            return hit is None, f"the app uses {hit.group(0)!r}" if hit else f"the app does not use /{c['app_lacks']}/"
        if "i2c_quiet" in c:   # {i2c_quiet: {model: mcp23017}, for: s}: no reads of it while nothing changes
            names = self.find(c["i2c_quiet"])
            if not names:
                return False, f"no {self.what(c['i2c_quiet'])} part"
            srv = self.sess.run.parts[names[0]]
            t0 = self.sess.run.vt
            await self.wait(c.get("for", 1.0))
            reads = [x for at, x in list(srv.trace) if at >= t0 and x.startswith("R ")]
            return not reads, f"{names[0]} read {len(reads)} times in {c.get('for', 1.0)} s with no input change" + \
                (" (poll it only when its INT pin says so)" if reads else "")
        if "has" in c:
            names = self.find(c["has"])
            return bool(names), f"has a {self.what(c['has'])}: {', '.join(names)}" if names else f"no {self.what(c['has'])} part"
        if "input" in c:
            names = self.find(c["input"])
            if not names:
                return False, f"no {self.what(c['input'])} part to drive"
            self.mark = len(self.sess.run.uart)
            for n in names[:1]:
                self.sess.part(n, c["input"]["value"], c["input"].get("what"))
            await self.wait(c.get("then", 0.5))
            return True, f"set {names[0]} ({self.what(c['input'])}) to {c['input']['value']}"
        if "set" in c:
            names = self.find(c["set"])
            if not names:
                return False, f"no {self.what(c['set'])} sensor"
            k = int(c["set"].get("nth", 0))   # nth: the second of two same-model sensors, ...
            if k >= len(names):
                return False, f"needs {k + 1} {self.what(c['set'])} sensors, found {len(names)}"
            self.mark = len(self.sess.run.uart)
            self.sess.set(names[k], c["set"]["input"], c["set"]["value"])
            await self.wait(c.get("then", 2.0))
            return True, f"set {names[k]} {c['set']['input']} to {c['set']['value']}"
        if "is_on" in c or "is_off" in c:
            sel = c.get("is_on") or c.get("is_off")
            want = "is_on" in c
            names = self.find(sel)
            states = {n: self.on(n) for n in names}
            ok = any(s is want for s in states.values())
            now = ", ".join(f"{n} {self.word(s)}" for n, s in states.items()) or "none"
            return ok, f"{sel['type']} should be {'on' if want else 'off'}: {now}"
        if "pixel" in c:   # {pixel: {model: ili9341}, at: [x, y], rgb: [r, g, b]}: a colour display shows it (16-bit colour)
            names = self.find(c["pixel"])
            if not names:
                return False, f"no {self.what(c['pixel'])} part"
            x, y = c["at"]
            with self.sess.run.parts[names[0]].lock:
                got = list(self.sess.run.models[names[0]].rgb_rows()[y][3 * x:3 * x + 3])
            return all(abs(a - b) <= 8 for a, b in zip(got, c["rgb"])), f"{names[0]} at {x},{y} should be {c['rgb']}: {got}"
        if "lit" in c or "dark" in c:   # {lit|dark: {type: led}, for: s}: lit = on or blinking; dark = never on
            want_lit = "lit" in c
            sel = c["lit"] if want_lit else c["dark"]
            names = self.find(sel)
            seen = {n: False for n in names}
            t0 = self.sess.run.vt
            while self.sess.run.vt - t0 < float(c.get("for", 1.5)) and self.bench.thread.is_alive():
                for n in names:
                    seen[n] = seen[n] or self.on(n) is True
                await self.wait(0.05)
            ok = any(seen.values()) if want_lit else bool(names) and not any(seen.values())
            return ok, f"{self.what(sel)} should be {'lit or blinking' if want_lit else 'dark the whole time'}: " + \
                (", ".join(f"{n} {'lit' if v else 'dark'}" for n, v in seen.items()) or "none")
        if "spins" in c or "stopped" in c:   # {spins: {type: motor}, dir: forward|reverse, rpm: [lo, hi], within: s}
            want_spin = "spins" in c           # {stopped: {type: motor}, within: s}: below 1 rpm
            sel = c["spins"] if want_spin else c["stopped"]
            names = [n for n in self.find(sel) if n in getattr(self.sess, "_motors", {})]
            if not names:
                return False, f"no {self.what(sel)} part"
            lo, hi = c.get("rpm", [1, float("inf")])
            sign = {"forward": 1, "reverse": -1}.get(c.get("dir"))

            def good(m):
                if not want_spin:
                    return abs(m.rpm) < 1
                r = m.rpm if sign is None else m.rpm * sign
                return lo <= (abs(r) if sign is None else r) <= hi
            t0 = self.sess.run.vt
            while True:
                hit = next((n for n in names if good(self.sess._motors[n])), None)
                if hit or self.sess.run.vt - t0 >= float(c.get("within", 3)) or not self.bench.thread.is_alive():
                    break
                await self.wait(0.05)
            now = ", ".join(f"{n} {self.sess._motors[n].rpm:.0f} rpm ({self.sess._motors[n].mode})" for n in names)
            want = (f"{c.get('dir', 'either way')} at {lo}..{hi} rpm" if want_spin else "stopped")
            return hit is not None, f"{self.what(sel)} should be {want}: {now}"
        if "outputs" in c:   # {outputs: {type: shift595}, bits: "QH..QA" e.g. "00000101", within: s}
            regs = getattr(self.sess, "_shiftregs", {})
            names = [n for n in self.find(c["outputs"]) if n in regs]
            if not names:
                return False, f"no {self.what(c['outputs'])} part"
            want = str(c["bits"])
            t0 = self.sess.run.vt
            while not any(regs[n].state()["bits"] == want for n in names) and self.sess.run.vt - t0 < float(c.get("within", 2)) \
                    and self.bench.thread.is_alive():
                await self.wait(0.05)
            now = {n: regs[n].state() for n in names}
            return any(x["bits"] == want for x in now.values()), f"{self.what(c['outputs'])} should hold {want} (QH..QA): " + \
                ", ".join(f"{n} holds {x['bits']} after {x['latches']} latches" for n, x in now.items())
        if "shows" in c:   # {shows: {type: sevenseg}, char: "5", within: s}: the digit's lit segments read as char
            # (a 74HC595 driving a digit, drives: sevenseg, counts too)
            regs = {n: x for n, x in getattr(self.sess, "_shiftregs", {}).items() if x.p["drives"] == "sevenseg"}
            names = [n for n in self.find(c["shows"]) if n in getattr(self.sess, "_seg_level", {}) or n in regs]
            if not names:
                return False, f"no {self.what(c['shows'])} part"
            from .panel import sevenseg_state
            want = str(c["char"])
            t0 = self.sess.run.vt
            while True:
                now = {n: regs[n].state() if n in regs else sevenseg_state(self.sess._panel[n], self.sess._seg_level[n])
                       for n in names}
                if any(s["char"] == want for s in now.values()) or self.sess.run.vt - t0 >= float(c.get("within", 2)) \
                        or not self.bench.thread.is_alive():
                    break
                await self.wait(0.05)
            ok = any(s["char"] == want for s in now.values())
            return ok, f"{self.what(c['shows'])} should show {want!r}: " + ", ".join(
                f"{n} shows {s['char']!r} (segments {s['segments'] or 'none'})" for n, s in now.items())
        if "reads" in c:   # {reads: {type: tm1637 | sevenseg4}, text: "12.34", within: s}: a display shows text
            tms = {**getattr(self.sess, "_tm1637", {}), **getattr(self.sess, "_muxes", {})}
            names = [n for n in self.find(c["reads"]) if n in tms]
            if not names:
                return False, f"no {self.what(c['reads'])} part"
            want = str(c["text"])
            good = lambda s: s.get("on", True) and s["text"] == want
            t0 = self.sess.run.vt
            while not any(good(tms[n].state()) for n in names) and self.sess.run.vt - t0 < float(c.get("within", 2)) \
                    and self.bench.thread.is_alive():
                await self.wait(0.05)
            now = {n: tms[n].state() for n in names}
            return any(good(s) for s in now.values()), f"{self.what(c['reads'])} should read {want!r}: " + ", ".join(
                f"{n} reads {s['text']!r}" + ("" if s.get("on", True) else " (display off)") for n, s in now.items())
        if "holds" in c:   # {holds: {type: tank}, pct: [lo, hi], for: s} or {holds: {type: room}, c: [lo, hi], ..}:
            # the tank's level or the room's temperature stays in the band the whole time
            scenes = {**getattr(self.sess, "_tanks", {}), **getattr(self.sess, "_rooms", {})}
            names = [n for n in self.find(c["holds"]) if n in scenes]
            if not names:
                return False, f"no {self.what(c['holds'])} part"
            x = scenes[names[0]]
            room = "c" in c
            value = (lambda: x.temp) if room else (lambda: x.pct)
            lo, hi = c["c"] if room else c["pct"]
            low = high = value()
            t0 = self.sess.run.vt
            while self.sess.run.vt - t0 < float(c.get("for", 10)) and self.bench.thread.is_alive():
                await self.wait(0.05)
                low, high = min(low, value()), max(high, value())
            unit = " C" if room else " %"
            extra = (f" (ambient {x.ambient:.1f} C)" if room else
                     f" ({x.overflow_s:.1f} s overflowing, {x.dry_s:.1f} s dry)")
            return lo <= low and high <= hi, (f"{names[0]} should stay at {lo}..{hi}{unit} for {c.get('for', 10)} s: "
                                              f"it went from {low:.1f} to {high:.1f}{unit}{extra}")
        if "turned" in c:   # {turned: {type: stepper}, turns: [lo, hi], within: s, lost_max: n}: the shaft position
            names = [n for n in self.find(c["turned"]) if n in getattr(self.sess, "_steppers", {})]
            if not names:
                return False, f"no {self.what(c['turned'])} part"
            lo, hi = c["turns"]
            lost_max = int(c.get("lost_max", 0))

            def good(s):
                return lo - 1e-9 <= s.pos / s.p["steps_per_rev"] <= hi + 1e-9 and s.lost <= lost_max
            t0 = self.sess.run.vt
            while True:
                hit = next((n for n in names if good(self.sess._steppers[n])), None)
                if hit or self.sess.run.vt - t0 >= float(c.get("within", 3)) or not self.bench.thread.is_alive():
                    break
                await self.wait(0.05)
            now = ", ".join(f"{n} at {s.pos / s.p['steps_per_rev']:.3f} turns ({s.pos} steps, {s.lost} lost)"
                            for n, s in ((n, self.sess._steppers[n]) for n in names))
            return hit is not None, f"{self.what(c['turned'])} should be at {lo}..{hi} turns, {lost_max} lost at most: {now}"
        if "fault" in c:   # {fault: {model: [...]}, mode: unplugged | noisy | none, then: s}
            names = self.find(c["fault"])
            if not names:
                return False, f"no {self.what(c['fault'])} part"
            self.mark = len(self.sess.run.uart)
            self.sess.fault(names[0], c["mode"])
            await self.wait(c.get("then", 2))
            return True, f"{names[0]}: {c['mode']}"
        if "follow" in c:   # {follow: {type: pot | model: lis3dh, input: x_mg}, signal: {offset, sine: {amp, hz}}, then: s}: simora/livefeed.py
            names = self.find({k: v for k, v in c["follow"].items() if k != "input"})
            if not names:
                return False, f"no {self.what(c['follow'])} part"
            self.sess.feed(names[0], c["signal"], c["follow"].get("input"))
            await self.wait(c.get("then", 2.0))
            self.mark = len(self.sess.run.uart)   # what is printed from now on was measured in the signal
            await self.wait(c.get("for", 2.0))
            return True, f"{names[0]} follows a signal"
        if "power" in c:   # {power: cycle, then: s}: the board off and on
            self.mark = len(self.sess.run.uart)
            self.sess.power()
            await self.wait(c.get("then", 3.0))
            return True, "power off and on"
        if "supply" in c:   # {supply: 2.3, then: s}: the supply voltage from now on
            self.mark = len(self.sess.run.uart)
            self.sess.supply(float(c["supply"]))
            await self.wait(c.get("then", 1.0))
            return True, f"the supply at {c['supply']} V"
        if "flash" in c:   # {flash: mark}, later {flash: {max_bytes: n}}: erased flash used up in between (QEMU boards)
            read = getattr(self.sess.run.engine, "flash_read", None)
            if not read:
                return False, "this engine's flash cannot be read while it runs"
            from .flashfill import used_up
            now = read(0, 1 << 24)
            if c["flash"] == "mark":
                self.flash_mark = now
                return True, "flash noted"
            used, most = sum(n for _, n in used_up(self.flash_mark, now)), c["flash"]["max_bytes"]
            return used <= most, f"{used} bytes of flash used up, limit {most}"
        if "offer" in c:   # {offer: [regex, text], then: s}: the app with that change goes on the update server as its next version
            app, n = re.subn(c["offer"][0], c["offer"][1], self.app or "", count=1)
            if not n:
                return False, f"the app has no line matching /{c['offer'][0]}/ to make the next version from"
            self.updates = []
            self.sess.listeners.append(lambda m: self.updates.append(m) if m.get("t") == "update" else None)
            self.mark = len(self.sess.run.uart)
            res = await self.bench.offer_update({"src/app.cpp": app}, self.parts)
            await self.wait(c.get("then", 1.0))
            return res["ok"], "the next version is offered" if res["ok"] else str(res.get("error") or res.get("errors"))
        if "update" in c:   # {update: {state: runs, version: 1, went_back: true}, within: s}: what the bootloader and the flash say
            waited = 0.0
            while not (hit := any(all(m.get(k) == v for k, v in c["update"].items()) for m in getattr(self, "updates", []))) and waited < c.get("within", 20):
                await self.wait(1.0)
                waited += 1.0
            if hit:
                self.mark = len(self.sess.run.uart)
            seen = "; ".join(f"{m['state']} {m.get('version', '')}{' (went back)' if m.get('went_back') else ''}" for m in getattr(self, "updates", []))
            return hit, f"update should come to {c['update']}: {seen or 'nothing happened'}"
        if "battery" in c:   # {battery: {max_ma: x}, for: s}: the estimated average current from now on (simora/battery.py)
            res = await self.bench.tool_battery(float(c.get("for", 10)))
            if isinstance(res, str) or "seconds" not in res:
                return False, str(res)
            top = ", ".join(f"{s['what']} {s['ma']:g} mA" for s in res["shares"][:3])
            return res["average_ma"] <= c["battery"]["max_ma"], f"{res['average_ma']:g} mA on average, at most {c['battery']['max_ma']:g} asked: {top}"
        if "stacks" in c:   # {stacks: {min_left: 256}}: every stack since power-up (simora/stacks.py)
            res = await self.bench.tool_memory()
            if isinstance(res, str) or not res.get("stacks"):
                return False, str(res)
            low = [f"{s['stack']} {s['left']}" for s in res["stacks"] if s["left"] < c["stacks"]["min_left"]]
            return not low, f"bytes left at the deepest, at least {c['stacks']['min_left']} asked: {', '.join(low) or 'all more'}"
        if "screen" in c:   # {screen: {model: ssd1306}, is: on, within: s}: the display is switched on or off, whatever its picture
            names, want = [n for n in self.find(c["screen"]) if hasattr(self.sess.run.models.get(n), "on")], bool(c["is"])
            t0 = self.sess.run.vt
            while names and not (hit := any(self.sess.run.models[n].on == want for n in names)) and self.sess.run.vt - t0 < float(c.get("within", 0)) and self.bench.thread.is_alive():
                await self.wait(0.1)
            return bool(names) and hit, f"{self.what(c['screen'])} should be {'on' if want else 'off'}"
        if "stress" in c:   # {stress: pass | warning}: simora/stress.py; the worst result that is still good enough
            res = await self.bench.tool_try_failures(float(c.get("window", 4)))
            if isinstance(res, str):
                return False, res
            bad = "; ".join(f"{t['what']}: {t['result']} ({t.get('text', '')})" for t in res.get("trials", []) if t["result"] != "ok")
            return res["result"] in {"pass": ("pass",), "warning": ("pass", "warning")}[c["stress"]], f"what goes wrong: {res['result']}" + (f": {bad}" if bad else "")
        if "toggles" in c:   # {toggles: {type: led}, by: {type: button}}: two presses, two changes
            leds, keys = self.find(c["toggles"]), self.find(c["by"])
            if not leds or not keys:
                return False, f"needs a {self.what(c['toggles'])} and a {self.what(c['by'])}"
            seen = []
            for _ in range(3):
                seen.append({n: self.on(n) for n in leds})
                if len(seen) == 3:
                    break
                self.sess.part(keys[0], 1)
                await self.wait(0.2)
                self.sess.part(keys[0], 0)
                await self.wait(0.5)
            ok = any(seen[0][n] is not None and seen[0][n] != seen[1][n] and seen[1][n] != seen[2][n] for n in leds)
            trail = "; ".join(f"{n}: " + " → ".join(self.word(s[n]) for s in seen) for n in leds)
            return ok, f"{self.what(c['toggles'])} after 0, 1, 2 presses of {keys[0]}: {trail}"
        if "press" in c:   # {press: {type: button}, hold: s, then: s}: press, hold it, release
            keys = self.find(c["press"])
            if not keys:
                return False, f"no {self.what(c['press'])} to press"
            self.mark = len(self.sess.run.uart)
            hold = float(c.get("hold", 0.2))
            b = f"bounce:{float(c['bounce_ms'])}" if c.get("bounce_ms") else None   # a real switch's contact bounce
            self.sess.part(keys[0], 1, *([b] if b else []))
            await self.wait(hold)
            self.sess.part(keys[0], 0, *([b] if b else []))
            await self.wait(c.get("then", 0.5))
            return True, f"pressed {keys[0]} for {hold} s"
        if "blinks" in c:   # {blinks: {type: led}, hz: [lo, hi], for: s}: hz [0, 0] means steady
            return await self.blinks(c)
        if "http" in c:   # {http: {path, reply, status}}: a browser's request to the device's server
            return await self.http(c["http"])
        if "mqtt_publish" in c:   # {mqtt_publish: {topic, payload}, then: s}: another client on the broker
            broker = self.sess.run.services.get("mqtt")
            if not broker:
                return False, "no MQTT broker in this session (the app starts no network)"
            self.mark = len(self.sess.run.uart)
            self.mqtt_mark = len(broker.messages)
            self.sess.mqtt(c["mqtt_publish"]["topic"], str(c["mqtt_publish"]["payload"]))
            await self.wait(c.get("then", 1.0))
            return True, f"published {c['mqtt_publish']['payload']!r} on {c['mqtt_publish']['topic']}"
        if "phone" in c:   # {phone: connect | disconnect | {write: text}, then: s}: the phone next to the device
            ble = self.sess.run.services.get("ble")
            if not ble:
                return False, "no Bluetooth LE in this session (the app does not use vr::ble)"
            self.mark, self.ble_mark = len(self.sess.run.uart), len(ble.events)
            act = c["phone"]
            if isinstance(act, dict):
                self.sess.ble("write", str(act["write"]))
            else:
                self.sess.ble(act)
            await self.wait(c.get("then", 1.0))
            if act == "connect" and not ble.ready:
                return False, "the phone did not get a connection (is the device advertising?)"
            if isinstance(act, dict) and not ble.ready:
                return False, "the phone is not connected"
            return True, f"phone: {act}"
        if "phone_seen" in c:   # {phone_seen: regex, within: s}: the device sent it to the phone (since the last input); lines may come in pieces
            ble = self.sess.run.services.get("ble")
            if not ble:
                return False, "no Bluetooth LE in this session (the app does not use vr::ble)"
            waited = 0.0
            while True:
                text = "".join(str(e["data"]) for e in ble.events[getattr(self, "ble_mark", 0):] if e["kind"] == "notify")
                hit = re.search(c["phone_seen"], text, re.I | re.M)
                if hit or waited >= c.get("within", 5):
                    break
                await self.wait(0.5)
                waited += 0.5
            return hit is not None, f"the phone got {hit[0]!r}" if hit else f"nothing the phone got matches /{c['phone_seen']}/ (got: {text[-120:]!r})"
        if "mqtt_seen" in c:   # {mqtt_seen: {topic, payload}, within: s}: the device published it (since the last input)
            broker = self.sess.run.services.get("mqtt")
            if not broker:
                return False, "no MQTT broker in this session (the app starts no network)"
            q, waited = c["mqtt_seen"], 0.0
            while True:
                hit = next((m for m in broker.messages[getattr(self, "mqtt_mark", 0):]
                            if m["client"] != "user" and re.fullmatch(q["topic"], m["topic"])
                            and re.search(q.get("payload", ""), str(m["payload"]))), None)
                if hit or waited >= c.get("within", 5):
                    break
                await self.wait(0.5)
                waited += 0.5
            if hit:
                return True, f"device published {hit['payload']!r} on {hit['topic']}"
            seen = sorted({m["topic"] for m in broker.messages if m["client"] != "user"})
            return False, f"no publish on {q['topic']} matching /{q.get('payload', '')}/ (device topics: {', '.join(seen) or 'none'})"
        if "lora_seen" in c:   # {lora_seen: <regex>, within: s}: the other end received it (since the start)
            air, waited = self.sess.run.services.get("lora"), 0.0
            if not air:
                return False, "no LoRa radio in this session"
            while not (hit := next((p for p in air.received() if re.search(c["lora_seen"], p["data"])), None)) and waited < c.get("within", 5):
                await self.wait(0.5)
                waited += 0.5
            if hit:
                return True, f"the other end received {hit['data']!r}"
            log = [f"{p.get('text') or repr(p['data'])}" + (f" lost: {p['lost']}" if p.get("lost") else "") for p in air.packets if p["dir"] != "tx"]
            return False, f"the other end received nothing matching /{c['lora_seen']}/ ({'; '.join(log[-4:]) or 'the radio sent nothing'})"
        if "modem_set" in c:   # {modem_set: {network: none}, then: s}: the mobile network changes
            if "modem" not in self.sess.run.services:
                return False, "no LTE modem in this session (the app has no Quectel object on the modem UART)"
            self.mark = len(self.sess.run.uart)
            mq = self.sess.run.services.get("mqtt")
            self.mqtt_mark = len(mq.messages) if mq else 0
            self.sess.modem(**c["modem_set"])
            await self.wait(c.get("then", 2.0))
            return True, "network " + ", ".join(f"{k}={v}" for k, v in c["modem_set"].items())
        if "modem_used" in c:   # {modem_used: true}: the app talks to the session's modem
            m = self.sess.run.services.get("modem")
            cmds = [e for e in m.events if e["kind"] == "cmd"] if m else []
            return (bool(cmds), f"{len(cmds)} AT commands" if cmds else "no LTE modem, or no AT command reached it")
        if "modbus_set" in c:   # {modbus_set: {table, start, values}}: what the meter measures now
            if "modbus" not in self.sess.run.services:
                return False, "no Modbus bus in this session"
            dev = sorted(self.sess.run.services["modbus"].devices)[0]
            s = c["modbus_set"]
            self.mark = len(self.sess.run.uart)
            self.sess.modbus(dev, s["table"], s["start"], s["values"])
            await self.wait(c.get("then", 2.0))
            return True, f"meter {s['table']} {s['start']} = {s['values']}"
        if "modbus_coil" in c:   # {modbus_coil: {address, is: 0/1}}: what the device wrote to the meter
            if "modbus" not in self.sess.run.services:
                return False, "no Modbus bus in this session"
            dev = self.sess.run.services["modbus"].devices[sorted(self.sess.run.services["modbus"].devices)[0]]
            got = dev.tables["coils"].get(int(c["modbus_coil"]["address"]))
            return got == int(c["modbus_coil"]["is"]), f"meter coil {c['modbus_coil']['address']} is {got}"
        if "serial" in c:
            rx = re.compile(c["serial"], re.I)
            lines = self._serial(since_mark=not c.get("anywhere"))
            hit = next((x for x in lines if rx.search(x)), None)
            return hit is not None, (f"serial shows {hit.strip()!r}" if hit else
                                     f"no serial line matches /{c['serial']}/ (last: {' | '.join(x.strip() for x in lines[-3:]) or 'nothing'})")
        if "no_serial" in c:
            rx = re.compile(c["no_serial"], re.I)
            hit = next((x for x in self._serial() if rx.search(x)), None)
            return hit is None, f"serial should not show {hit.strip()!r}" if hit else f"no serial line matches /{c['no_serial']}/"
        return False, f"unknown check {c}"

    async def blinks(self, c: dict) -> tuple:
        """Samples the output every slice for `for` seconds; the rate is changes / 2 / seconds."""
        names = self.find(c["blinks"])
        if not names:
            return False, f"no {self.what(c['blinks'])} part"
        span, step = float(c.get("for", 2.0)), 0.05
        changes = {n: 0 for n in names}
        last = {n: self.on(n) for n in names}
        t0 = self.sess.run.vt
        while self.sess.run.vt - t0 < span and self.bench.thread.is_alive():
            await self.wait(step)
            for n in names:
                now = self.on(n)
                if now != last[n]:
                    changes[n] += 1
                    last[n] = now
        took = max(self.sess.run.vt - t0, step)
        for n in names:   # on a pin of the board: its own edges, not what the 20 looks a second saw of them
            g = self.sess.gpio.get(n, {})
            edges = [at for p, lv, at, prev in getattr(self.sess.run, "pin_events", []) if p == g.get("pin") and prev is not None and at >= t0]
            if edges and not g.get("via"):
                changes[n] = len(edges)
        lo, hi = c.get("hz", [0, 0])
        rates = {n: changes[n] / 2 / took for n in names}
        ok = any(lo <= r <= hi for r in rates.values())
        want = "steady" if hi == 0 else f"{lo} to {hi} Hz"
        return ok, f"{self.what(c['blinks'])} should be {want}: " + ", ".join(f"{n} {r:.1f} Hz" for n, r in rates.items())

    async def http(self, q: dict) -> tuple:
        r = await self.bench.device_http(q["path"], q.get("method", "GET"), q.get("body", ""), q.get("port", 80))
        if "error" in r:
            return False, r["error"]
        want = q.get("status", 200)
        if r["status"] != want:
            return False, f"{q.get('method', 'GET')} {q['path']}: status {r['status']}, expected {want}"
        if "reply" in q and not re.search(q["reply"], r["body"], re.I | re.S):
            return False, f"GET {q['path']}: no /{q['reply']}/ in {r['body'][:120]!r}"
        return True, f"GET {q['path']}: {r['status']}{', gzip' if r.get('encoding') == 'gzip' else ''}, {r['body'].strip()[:80]!r}"

    async def run(self, checks: list) -> list:
        out = []
        for c in checks:
            try:
                ok, why = await self.step(c)
            except Exception as ex:   # a part the session does not have, a dead engine
                ok, why = False, f"error: {ex}"
            out.append({"check": c, "ok": ok, "detail": why})
        return out


class Recorder:
    """The page messages a run produced (the transcript), without the per-slice noise."""
    KEEP = {"chat", "build", "project", "error", "uart"}

    def __init__(self):
        self.msgs = []

    def __call__(self, m: dict):
        if m.get("t") in self.KEEP and m.get("state") != "progress":
            self.msgs.append(m)


async def run_task(task: dict, model, work: Path, pool) -> dict:
    """One model on one task: the assistant builds, then the checks drive its session."""
    from .agent import MODELS, Agent
    from .app import Bench
    rec = Recorder()
    bench = Bench(work, pool, rec)
    built = {}
    orig = bench.tool_build_and_run

    async def tracked(board, app_cpp, parts, web=None):   # the checks need the parts of the last good build
        res = await orig(board, app_cpp, parts, web)
        if res.get("ok"):
            built.update(board=board, app=app_cpp, parts=parts, web=web or {})
        return res
    bench.tool_build_and_run = tracked
    if task.get("hide_params") and hasattr(model, "tools"):   # the model must find the behaviour on its own
        from .agent import tools_for
        model.tools = tools_for(task["hide_params"])
    agent = Agent(bench, model, rec)
    t0 = time.monotonic()
    prompt = task["prompt"].strip() + f"\n\nUse the {task['board']} board."
    try:
        await asyncio.wait_for(agent.ask(prompt), timeout=task.get("timeout_s", 900))
        timed_out = False
    except asyncio.TimeoutError:
        timed_out = True
    seconds = round(time.monotonic() - t0, 1)
    checks = []
    if built:   # grade a fresh start of the last good build, not the session the model left (inputs it set)
        files = {"src/app.cpp": built["app"], **{k if k.startswith("web/") else "web/" + k.lstrip("/"): v
                                                 for k, v in built["web"].items()}}
        fresh = await bench.build_run(built["board"], files, built["parts"])
        if fresh.get("ok") and bench.sess:
            for _ in range(240):   # the engine may take a while to start when the machine is busy
                if hasattr(bench.sess.run, "engine") or not bench.thread.is_alive():
                    break
                await asyncio.sleep(0.5)
            await bench.wait_vt(1.5)   # past boot, as the model's own session was
            checks = await Check(bench, built["parts"], built["app"], fresh.get("size")).run(task["checks"])
        else:
            checks = [{"check": "fresh start", "ok": False, "detail": f"the last good build did not start again: {fresh.get('error') or fresh}"}]
    await bench.stop_session()
    passed = bool(checks) and all(c["ok"] for c in checks)
    price = MODELS.get(getattr(model, "id", ""), {}).get("price")
    st = agent.stats
    if "cost" in st:   # what the provider charged (OpenRouter reports it per call)
        cost = round(st["cost"], 4)
    else:
        cost = round((st["input"] * price[0] + st["output"] * price[1]) / 1e6, 4) if price else None
    return {"task": task["id"], "model": getattr(model, "id", "scripted"), "pass": passed,
            "score": round(sum(c["ok"] for c in checks) / len(task["checks"]), 2) if checks else 0.0,
            "built": bool(built), "board": built.get("board"), "timed_out": timed_out, "seconds": seconds,
            "stats": st, "cost_usd": cost, "checks": checks, "app": built.get("app"), "parts": built.get("parts"),
            "web": built.get("web") or None,
            "transcript": rec.msgs}


def scripted_build(task: dict, which: str):
    """A ScriptedModel that builds the task's reference (or broken) app and stops: the selftest."""
    from .agent import ScriptedModel
    app = task["reference"]["app"] if which == "reference" else task["broken"]
    web = task["reference"].get("web") or {}
    m = ScriptedModel([[{"type": "tool_use", "id": "b1", "name": "build_and_run",
                         "input": {"board": task["board"], "app_cpp": app, "parts": task["reference"]["parts"],
                                   **({"web": web} if web else {})}}],
                       [{"type": "text", "text": "done"}]])
    m.id = which
    return m


async def run_all(models: list, tasks: list, out: Path, pool, say=print, max_cost: float | None = None) -> dict:
    """Every model on every task; stops before the next run once the runs so far cost max_cost (USD)."""
    out.mkdir(parents=True, exist_ok=True)
    results, runs = [], {}
    for model in models:
        for task in tasks:
            mid = getattr(model, "id", "model")
            n = runs[(mid, task["id"])] = runs.get((mid, task["id"]), 0) + 1   # --repeat: the run's number
            spent = sum(r["cost_usd"] or 0 for r in results)
            if max_cost is not None and spent >= max_cost:
                say(f"stopped: ${spent:.2f} spent, the limit is ${max_cost:.2f} (--max-cost)")
                return _write(out, results, tasks)
            say(f"{mid} / {task['id']}{f' (run {n})' if n > 1 else ''} ...")
            r = await run_task(task, model,
                               out / "work" / f"{mid.replace('/', '_').replace(':', '_')}-{task['id']}", pool)
            r["run"] = n
            (out / "transcripts").mkdir(exist_ok=True)
            (out / "transcripts" / f"{r['model'].replace('/', '_').replace(':', '_')}-{task['id']}{f'-{n}' if n > 1 else ''}.json").write_text(json.dumps(r, indent=1))
            results.append({k: v for k, v in r.items() if k != "transcript"})
            say(f"  {'PASS' if r['pass'] else 'FAIL'} score {r['score']} in {r['seconds']} s, "
                f"{r['stats']['calls']} calls, {r['stats']['build_failures']} failed builds, cost {r['cost_usd']}")
            _write(out, results, tasks)
    return _write(out, results, tasks)


def summary(results: list) -> list:
    by = {}
    for r in results:
        s = by.setdefault(r["model"], {"model": r["model"], "tasks": 0, "passed": 0, "score": 0.0, "seconds": 0.0,
                                       "cost_usd": 0.0, "calls": 0, "build_failures": 0})
        s["tasks"] += 1
        s["passed"] += r["pass"]
        s["score"] += r["score"]
        s["seconds"] += r["seconds"]
        s["cost_usd"] += r["cost_usd"] or 0
        s["calls"] += r["stats"]["calls"]
        s["build_failures"] += r["stats"]["build_failures"]
    for s in by.values():
        s["score"] = round(s["score"] / s["tasks"], 2)
        s["seconds"] = round(s["seconds"], 1)
        s["cost_usd"] = round(s["cost_usd"], 4)
    return sorted(by.values(), key=lambda s: (-s["passed"], -s["score"], s["cost_usd"]))


def _write(out: Path, results: list, tasks: list) -> dict:
    doc = {"format": 1, "when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "summary": summary(results),
           "tasks": list({t["id"]: {"id": t["id"], "title": t["title"], "board": t["board"], "prompt": t["prompt"].strip()}
                          for t in tasks}.values()),
           "results": results}
    (out / "results.json").write_text(json.dumps(doc, indent=1))
    return doc


def main(args) -> int:
    from .agent import MODELS, available_models, make_model
    from .build import BuildPool
    tasks = load_tasks(args.tasks.split(",") if args.tasks else None)
    out = Path(args.out)
    pool = BuildPool(slots=1)
    if args.selftest:
        results, rows = [], []

        async def go():
            for t in tasks:
                for which in ("reference", "broken"):
                    r = await run_task(t, scripted_build(t, which), out / "work" / f"{which}-{t['id']}", pool)
                    want = which == "reference"
                    ok = r["pass"] == want and r["built"]   # a broken app that does not compile shows nothing about the checks
                    results.append(ok)
                    rows.append((t["id"], which, ok, "" if ok else "; ".join(
                        c["detail"] for c in r["checks"] if c["ok"] != want) or ("not built" if not r["built"] else "")))
                    print(f"{'ok ' if ok else 'BAD'} {t['id']} {which}: pass={r['pass']} score={r['score']}"
                          + ("" if ok else "\n    " + "\n    ".join(f"{'+' if c['ok'] else '-'} {c['detail']}" for c in r["checks"])
                             + ("" if r["built"] else f"\n    not built: {[m for m in r['transcript'] if m.get('t') == 'build'][-1:]}"))
                          + ("".join(f"\n    - {c['detail']}" for c in r["checks"] if not c["ok"]) if ok and not want else ""),
                          flush=True)
        asyncio.run(go())
        print(f"selftest: {sum(results)}/{len(results)} as expected")
        if getattr(args, "junit", None):
            from .junit import from_selftest
            from_selftest(rows, args.junit)
        return 0 if all(results) else 1
    if args.set:
        want = [k for k, m in MODELS.items() if m.get("set") == args.set]
    else:
        want = args.models.split(",") if args.models else [m["id"] for m in available_models()]
    models = []
    for mid in want:
        m = make_model(mid)
        if m is None:
            have = MODELS.get(mid)
            print(f"skip {mid}: " + ("unknown model" if not have else f"no {have['provider']} key in the environment"))
            continue
        models.append(m)
    if not models:
        print("no model to run: set ANTHROPIC_API_KEY, MOONSHOT_API_KEY or OPENROUTER_API_KEY (see simora eval --list)")
        return 2
    doc = asyncio.run(run_all(models, tasks * max(1, args.repeat), out, pool, max_cost=args.max_cost))
    print("\nmodel                         pass  score   time s   cost $  calls  failed builds")
    for s in doc["summary"]:
        print(f"{s['model']:<28} {s['passed']:>2}/{s['tasks']:<2} {s['score']:>5} {s['seconds']:>8} {s['cost_usd']:>8} {s['calls']:>6} {s['build_failures']:>6}")
    print(f"\nresults: {out / 'results.json'}")
    if getattr(args, "junit", None):
        from .junit import from_eval
        from_eval(doc["results"], args.junit)
    return 0
