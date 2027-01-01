# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How a firmware takes failing parts and power cuts: `simora stress <scenario.yaml>`.

The scenario's steps bring the app to its normal work. Simora then watches it for a while, and in the same run unplugs every
I2C and SPI part and plugs it in again, disturbs it, leaves it out at power-up, lets one part of each I2C bus hold SDA low (boards of Renode), lets the supply sag where the board models it, and cuts the power at several moments,
also right after a flash sector was erased, where the app erases one (Renode and QEMU). Nothing has to be known about the app: it is compared with itself. A line's shape is the line with its numbers taken out ("TEMP 23.5 C" -> "TEMP # C").

  crash     a panic, a fault handler or a watchdog spoke, or the app started again by itself
  hang      the app printed and does not any more, or it no longer talks to any part; one missing part stops the rest
  lost      the part is back and lines the app printed before are not, or it never talks to the part again
            ... or a number the app keeps over power cuts is back at its value of the very first start
  wear      the app erases a flash sector in its normal work so often that it is worn out within a year
  overflow  a task's stack, or main's, ran over its end (simora/stacks.py; engines that let the RAM be read)
  stack     a warning: a stack was nearly full; what an app does about an error often goes deepest
  silent    a warning: the part is gone and nobody learns about it: the app prints on in the same shapes, or nothing at all
"""
import json
import re
import socket
import threading
import time
from pathlib import Path

from .check import has_supply
from .faults import can_fail, fail, holds
from .stacks import narrow

NUMBER = re.compile(r"[-+]?(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)")
PANIC = re.compile(r"Guru Meditation|panic'ed|abort\(\) was called|assert failed|HardFault|Hard fault|[Tt]ask watchdog|[Ss]tack overflow|"
                   r"Backtrace:|MemManage|BusFault|UsageFault|VR_FATAL|^\[F\]|rst:0x[0-9a-f]+ \((?!POWERON|SPI_FAST)")
RESET_TOLD = re.compile(r"rst:0x|[Bb]rown-?out")   # what the ESP32 family says when its supply sagged: no crash then
BAD = ("crash", "hang", "lost", "wear", "overflow")
APP_GOES_ON = ("wear", "overflow")   # no need to start the app again after these
CUTS = 3
SAG_S = (0.02, 1.0)   # the two sags: a load that switches on, a battery that is pulled and comes back
MOST_WINDOW_S = 20.0   # an app with a slower line needs a longer `window` from the user


def sags(board: dict) -> tuple:
    """Volts of a supply that warns but lets the chip run (the STM32's PVD, the brown-out interrupts), and volts that stop or restart it; () where the supply
    is not modelled. The ESP32 family has one level, at which ESP-IDF restarts the chip."""
    if not has_supply(board):
        return ()
    return (2.2, 2.2) if board.get("engine") == "qemu" else (1.75, 1.5) if str(board.get("platform", "")).endswith("nrf52840.repl") else (1.95, 1.5)


def shape(line: str) -> str:
    return NUMBER.sub("#", line).strip()


def number(text: str) -> float:
    return float(int(text, 16)) if "x" in text else float(text)


def firsts(lines) -> dict:
    """{shape: the numbers of the first line of that shape}"""
    out = {}
    for line in lines:
        out.setdefault(shape(line), NUMBER.findall(line))
    return out


def forgotten(starts: list, now: dict) -> str:
    """The first line with a number that every ordinary power cut kept away from its value at the very first start (counted on, or stayed) and that
    is back there now; "" when there is none. A reading that jumps up and down is no kept number."""
    first, later = starts[0], starts[1:]
    for key, numbers in now.items():
        if key not in first or len(later) < CUTS or not all(key in s for s in later):
            continue
        for i, text in enumerate(numbers):
            a, seen = number(first[key][i]), [number(s[key][i]) for s in later]
            steps = {(y > x) - (y < x) for x, y in zip([a, *seen], seen)}
            kept = steps in ({1}, {-1}) or (len(set(seen)) == 1 and seen[0] != a)
            if kept and number(text) == a:
                return f"{text} in \"{key}\""
    return ""


class Stress:
    def __init__(self, run, window: float = 4.0, say=lambda text: None, settle: float | None = None):
        self.run, self.window, self.say = run, window, say
        self.settle = settle or max(window, min(30.0, run.vt))   # how long the app takes to its normal work: as the first time
        self.findings, self.trials = [], []
        self.told = set()      # (stack, kind) that a finding names
        self.first = None      # the shape of the first line after power-up
        self.normal = set()    # shapes of the app's normal work
        self.talks = set()     # parts it talks to in its normal work
        self._sagged = False   # the trial runs in which the ESP32 may tell of a brown-out
        self._resets = (None, 0)   # the engine and how often its chip had restarted
        self.flash = getattr(run, "flash", None)
        self.starts = [firsts(text for _, text in run.uart)]   # {shape: its first numbers} of the very first start, then of the ordinary power cuts
        self.erases = {}   # "start" | "work" -> how often the app erases flash then

    # --- watching ---
    def watch(self, seconds: float) -> tuple:
        """Runs on; (the lines, {part: transfers that the part answered}). What the device says over the network counts as lines too."""
        r = self.run
        broker = getattr(r, "services", {}).get("mqtt")
        said = len(broker.messages) if broker else 0
        lines, marks = len(r.uart), {n: len(p.trace) for n, p in r.parts.items()}
        asked = [self._ask(port, host) for port, host in (getattr(r, "served", None) or {}).items()]
        r.advance(seconds)
        until, patience = r.vt + seconds, time.monotonic() + 10
        while any(t.is_alive() for t, _ in asked) and r.vt < until and time.monotonic() < patience:
            r.advance(0.1)   # the computer's side of the connection takes its own time
        out = [text for _, text in r.uart[lines:]]
        out += [f"MQTT {m['topic']} {m['payload']}" for m in (broker.messages[said:] if broker else []) if m["client"] != "user"]
        out += [f"HTTP port {port} answers" for port, (_, got) in zip(getattr(r, "served", None) or {}, asked) if got]
        return out, {n: self._answered(p.trace[marks[n]:]) for n, p in r.parts.items()}

    @staticmethod
    def _ask(port: int, host_port: int) -> tuple:
        """A browser that asks the device's server for a page, in its own thread; (the thread, a list that gets the answer)."""
        got = []

        def go():
            end = time.monotonic() + 8
            while not got and time.monotonic() < end:
                try:
                    with socket.create_connection(("127.0.0.1", host_port), timeout=3) as c:
                        c.sendall(b"GET / HTTP/1.0\r\nHost: device\r\n\r\n")
                        if data := c.recv(256):
                            got.append(data)
                except OSError:
                    pass
                time.sleep(0.1)
        t = threading.Thread(target=go, daemon=True)
        t.start()
        return t, got

    @staticmethod
    def _answered(trace: list) -> int:
        """Transfers in a bus trace that reached a part: not refused, not only released lines."""
        def alive(text):
            data = text.split(">")[-1].split()
            return not text.startswith("N ") and not (">" in text and data and set(data) == {"FF"})
        return sum(alive(text) for _, text in trace)

    def learn(self):
        """The normal work: shapes that come in both halves of the time, so a line that comes once is none."""
        r = self.run
        self.first = shape(r.uart[0][1]) if r.uart else None
        self.window = max(self.window, min(MOST_WINDOW_S, 2 * self.rhythm() + 0.5))
        if self.flash:
            self.flash.sectors = {}   # what the start erased is no pace
        a, ta = self.watch(self.window)
        some = self.erased()
        b, tb = self.watch(self.window)
        self.erases["work"] = self.erased() if 0 < some < self.erased() else 0
        self.normal = {shape(x) for x in a} & {shape(x) for x in b}
        self.talks = {n for n in ta if ta[n] and tb[n]}
        found = len(self.findings)
        self.deep("normal work")
        if self.findings[found:]:
            self.trials.append({"what": "normal work", "result": self.findings[found]["kind"], "text": self.findings[found]["text"]})

    def deep(self, what: str):
        """Stacks that got nearly full or ran over since the last look, each once."""
        for s, text in narrow(self.run.stacks() if hasattr(self.run, "stacks") else None):
            kind = "stack" if s["left"] else "overflow"
            if (key := (s["stack"], kind)) not in self.told:
                self.told.add(key)
                self.find(kind, what, text)

    def rhythm(self) -> float:
        """Seconds between two lines of the slowest shape that has come back since the last power-up: an app that says something every 5 s hangs in no window of 4 s."""
        last, slowest = {}, 0.0
        for at, text in self.run.uart:
            if at >= getattr(self.run, "t0", 0.0):
                key = shape(text)
                slowest = max(slowest, at - last.get(key, at))
                last[key] = at
        return slowest

    def erased(self) -> int:
        return self.flash.total() if self.flash else 0

    def wear(self):
        def go(what):
            for _ in range(5):   # until a sector was erased often enough to know its pace
                if "life_years" in self.flash.summary(self.run.vt)["worst"]:
                    break
                self.watch(self.window)
            if note := self.flash.note(self.run.vt, years=1):
                self.find("wear", what, note)
        self.trial("flash wear", go)

    def panics(self, lines: list) -> str | None:
        return next((x for x in lines if PANIC.search(x) and not (self._sagged and RESET_TOLD.search(x))), None)

    def judge(self, what: str, lines: list, answered: dict, restarted_ok: bool = False, gone: str = "", quiet_ok: bool = False) -> str | None:
        """crash or hang in what was just seen; gone: the part on trial, quiet_ok: it cannot answer now."""
        if hit := self.panics(lines):
            return self.find("crash", what, f"the app crashed: {hit.strip()[:100]}")
        if not restarted_ok and self._restarted(lines):
            return self.find("crash", what, "the app started again by itself")
        if self.normal and not lines and not quiet_ok:
            return self.find("hang", what, "the app printed nothing any more")
        others = self.talks - {gone}
        if (not self.normal or quiet_ok and not lines) and others and not any(answered[n] for n in others):
            return self.find("hang", what, f"everything else waits for {gone}" if quiet_ok else "the app no longer talks to any part")
        return None

    def works(self, lines: list, after: list, answered: dict) -> bool:
        """All of the normal work in `after`, and nothing in `lines` that a finding could come from."""
        return bool(self.normal) and self.normal <= {shape(x) for x in after} and all(answered[n] for n in self.talks) \
            and not self.panics(lines) and not self._restarted(after)

    def _restarted(self, lines: list) -> bool:
        """The engine counts the chip's own restarts (Renode); on ESP32 the ROM's first line tells."""
        engine = getattr(self.run, "engine", None)
        if hasattr(engine, "resets"):
            seen, self._resets = self._resets if self._resets[0] is engine else (engine, 0), (engine, engine.resets())
            return self._resets[1] > seen[1]
        return bool(self.first) and self.first not in self.normal and any(shape(x) == self.first for x in lines)

    def find(self, kind: str, what: str, text: str) -> str:
        self.findings.append({"kind": kind, "what": what, "text": text, "at_s": round(self.run.vt, 3)})
        return kind

    def back(self, what: str, lines: list, answered: dict, part: str | None = None) -> str | None:
        """lost: what the app did before does not come again."""
        if gone := sorted(self.normal - {shape(x) for x in lines}):
            return self.find("lost", what, "no longer printed: " + "; ".join(gone[:3]))
        quiet = [n for n in self.talks if not answered.get(n) and part in (None, n)]
        if quiet:
            return self.find("lost", what, "the app no longer talks to " + ", ".join(quiet))
        return None

    # --- trials ---
    def fault(self, part: str, mode: str):
        fail(self.run, part, mode)

    def restart(self):
        """After a finding the next trial needs a working app: power off and on."""
        self.run.power_cycle()
        self.run.advance(self.settle)

    def trial(self, what: str, go) -> None:
        n = len(self.findings)
        self.say(what)
        go(what)
        self.deep(what)
        found = self.findings[n:]
        self.trials.append({"what": what, "result": found[0]["kind"] if found else "ok", **({"text": found[0]["text"]} if found else {})})
        if any(f["kind"] in BAD and f["kind"] not in APP_GOES_ON for f in found):
            self.restart()

    def unplug(self, part: str):
        def go(what):
            self.fault(part, "unplugged")
            lines, answered = self.watch(self.window)
            bad = self.judge(what, lines, answered, gone=part, quiet_ok=True)
            self.fault(part, "none")
            if bad:
                return
            if part in self.talks and self.normal and {shape(x) for x in lines} <= self.normal and \
                    self.normal <= {shape(x) for x in lines}:
                self.find("silent", what, "the app prints on as if the part were there")
            after, answered = self.watch(self.window)   # time to notice and to begin again
            if self.judge(what + ", back", after, answered, gone=part):
                return
            if self.normal and not lines:   # it was no hang: the app goes on now
                self.find("silent", what, "the app prints nothing while the part is gone, not even that")
            after, answered = self.watch(self.window)
            self.judge(what + ", back", after, answered, gone=part) or self.back(what + ", back", after, answered, part)
        self.trial(f"{part} unplugged", go)

    def disturb(self, part: str):
        def go(what):
            self.fault(part, "noisy")
            lines, answered = self.watch(self.window)
            bad = self.judge(what, lines, answered)
            self.fault(part, "none")
            if not bad:
                self.watch(self.window)
                after, answered = self.watch(self.window)
                self.judge(what + ", quiet again", after, answered) or self.back(what + ", quiet again", after, answered, part)
        self.trial(f"{part} disturbed", go)

    def hold(self, part: str, bus: str):
        """The part holds SDA low until somebody clocks it out. Only the app can do that, so the part does not let go for the verdict."""
        def go(what):
            self.fault(part, "stuck")
            self.watch(self.window)   # time to notice
            after, answered = self.watch(self.window)
            self.judge(what, after, answered) or self.back(what, after, answered)
            self.fault(part, "none")
        self.trial(f"{part} holds {bus}", go)

    def stretch(self, part: str, bus: str):
        """The part keeps SCL low for a while: an app that waits for the clock without a limit stands still for as long."""
        def go(what):
            self.fault(part, "stretching")
            self.watch(self.window)   # time to notice
            lines, answered = self.watch(self.window)
            bad = self.judge(what, lines, answered, gone=part)
            self.fault(part, "none")
            if not bad:
                self.watch(self.window)
                after, answered = self.watch(self.window)
                self.judge(what + ", free again", after, answered) or self.back(what + ", free again", after, answered)
        self.trial(f"{part} stretches {bus}", go)

    def missing(self, part: str):
        """The part is not there at power-up and comes later. How the app waits for it is its own matter, also with restarts."""
        def go(what):
            self.fault(part, "unplugged")
            self.run.power_cycle()
            self.watch(self.settle)
            self.fault(part, "none")
            self.watch(self.settle)
            after, answered = self.watch(self.window)
            self.back(what + ", back", after, answered, part)
        self.trial(f"{part} missing at power-up", go)

    def cut(self, n: int):
        def go(what):
            self.run.advance(self.window * (0.13 + 0.37 * n) % self.window)   # not always at the same point of the app's loop
            self.run.power_cycle()
            before = self.erased()
            self.starts.append(firsts(self.after_cut(what, n > 0)))
            self.erases["start"] = max(self.erases.get("start", 0), self.erased() - before)
        self.trial(f"power cut {n + 1}", go)

    def sag(self, volts: float, seconds: float):
        """The supply falls for a while. Whether the chip warns, restarts or stands still is the chip's matter; afterwards the app has to work as before."""
        def go(what):
            self._sagged = True
            self.run.supply(volts)
            self.run.advance(seconds)
            self.run.supply(float(self.run.board.get("vdd", 3.3)))
            self.after_cut(what, True)
            self._sagged = False
        self.trial(f"supply at {volts:g} V for {seconds:g} s", go)

    def after_cut(self, what: str, brief: bool = False) -> list:
        """What the app says from power-up on. brief: a cut like one that was watched in full; it ends when the normal work is back, and only then."""
        head, seen = [], {}
        if brief and self.normal:
            head, seen = self.watch(self.window / 2)
            after, answered = self.watch(self.window / 2)
            head += after
            if self.works(head, after, answered):
                return head
            seen = {n: seen[n] + answered[n] for n in seen}
        lines, answered = self.watch(self.settle - self.window if seen else self.settle)   # the rest of it
        lines, answered = head + lines, {n: answered[n] + seen.get(n, 0) for n in answered}
        if not self.judge(what, lines, answered, restarted_ok=True):
            after, answered = self.watch(self.window)
            self.judge(what, after, answered) or self.back(what, after, answered)
        return lines

    def cut_erase(self, place: str, n: int):
        """The power goes at the end of the n-th erase: what the app keeps must be the old or the new, not what the first start had."""
        def go(what):
            if place == "start":
                self.run.power_cycle()
            if not self.run.cut_at_erase(n, self.settle if place == "start" else 3 * self.window):
                return
            found = len(self.findings)
            now = firsts(self.after_cut(what, n > 1))
            if len(self.findings) == found and (gone := forgotten(self.starts, now)):
                self.find("lost", what, f"what the app keeps is gone, as at the very first start: {gone}")
        self.trial(f"power cut at a flash erase, {place} {n}", go)

    def parts(self) -> list:
        return [p["name"] for p in self.run.board.get("parts", []) if can_fail(p)]

    def holders(self) -> list:
        """[(part, bus, the faults of its lines)]: one part for each I2C bus, since they all hold the same line."""
        engine, one = self.run.board.get("engine"), {}
        for p in reversed(self.run.board.get("parts", [])):
            if modes := holds(p, engine):
                one[f"{p['pins']['sda']}/{p['pins']['scl']}" if p["bus"] == "i2c" else p["bus"]] = (p["name"], modes)
        return [(part, bus, modes) for bus, (part, modes) in one.items()]

    def all(self) -> dict:
        self.learn()
        if self.erases["work"]:
            self.wear()
        for part in self.parts():
            self.unplug(part)
            self.disturb(part)
            self.missing(part)
        for part, bus, modes in self.holders():
            if "stuck" in modes:
                self.hold(part, bus)
            if "stretching" in modes:
                self.stretch(part, bus)
        for volts, seconds in zip(sags(self.run.board), SAG_S):
            self.sag(volts, seconds)
        for n in range(CUTS):
            self.cut(n)
        for place in ("start", "work"):
            for n in range(min(CUTS, self.erases.get(place, 0))):
                self.cut_erase(place, n + 1)
        return self.result()

    def result(self) -> dict:
        kinds = [f["kind"] for f in self.findings]
        return {"result": "fail" if any(k in BAD for k in kinds) else "warning" if kinds else "pass",
                "normal": sorted(self.normal), "talks_to": sorted(self.talks), "trials": self.trials, "findings": self.findings,
                "time_virtual_s": round(self.run.vt, 1)}


def stress(scenario: Path, out: Path, exe: str | None = None, window: float = 4.0, say=lambda text: None) -> dict:
    from .engines.renode import EngineError
    from .runner import Run, ScenarioError
    out.mkdir(parents=True, exist_ok=True)
    run = None
    try:
        run = Run(scenario, out, exe)
        run.uses_pins = run.uses_pins or any(holds(p, run.board.get("engine")) for p in run.board.get("parts", []))   # a held line goes over the pins' channel
        run.start()
        steps = run.steps()
        if bad := next((s for s in steps if s["result"] == "fail"), None):
            res = {"result": "error", "error": f"the scenario itself fails at step {bad['n']} ({bad['step']}): stress needs a working app"}
        else:
            res = Stress(run, window, say).all()
    except (ScenarioError, EngineError, ValueError, KeyError) as ex:
        res = {"result": "error", "error": str(ex)}
    finally:
        if run is not None:
            if hasattr(run, "engine"):
                run.engine.close()
            for s in [*run.parts.values(), *run.spi_buses.values(), *run.services.values()]:
                s.close()
            if getattr(run, "udp_net", None):
                run.udp_net.close()
    res = {"scenario": str(scenario), **res}
    (out / "stress.json").write_text(json.dumps(res, indent=1) + "\n")
    return res


def text(res: dict) -> str:
    """What a person reads."""
    if res["result"] == "error":
        return "error: " + res["error"]
    w = max(len(t["what"]) for t in res["trials"]) if res["trials"] else 0
    lines = [f"{t['result']:<7}{t['what']:<{w}}  {t.get('text', '')}".rstrip() for t in res["trials"]]
    words = {"pass": "the app takes all of it", "warning": "the app goes on, but does not say that a part is gone", "fail": "the app does not take all of it"}
    return "\n".join([*lines, f"{res['result']}: {words[res['result']]}"])
