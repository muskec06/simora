"""Scenario runner: firmware + board + timeline of stimuli and expectations -> report.json.

Virtual time advances in small slices (QUANTUM) through the engine's monitor, so each expectation is
checked against what the firmware printed or put on the bus by a given virtual time. The device models
run in this process; a `set` step changes a model input between two slices.
"""
import json
import re
import time
from pathlib import Path

import yaml

from . import __version__, model
from .bridge import ModelServer
from .engines.renode import SOCKET_I2C, EngineError, Renode, default_exe

QUANTUM = 0.1   # seconds of virtual time per monitor round trip


def seconds(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([\d.]+)\s*(ms|s)?\s*", str(v))
    if not m:
        raise ValueError(f"not a duration: {v!r}")
    return float(m.group(1)) / (1000.0 if m.group(2) == "ms" else 1.0)


class Run:
    def __init__(self, scenario: Path, out: Path, exe: str | None = None):
        self.path = scenario.resolve()
        self.base = self.path.parent
        self.sc = yaml.safe_load(self.path.read_text())
        board = self.sc["board"]
        self.board = board if isinstance(board, dict) else yaml.safe_load((self.base / board).read_text())
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.exe = exe or default_exe()
        self.vt = 0.0
        self.timeout = seconds(self.sc.get("timeout", "10s"))
        self.uart, self._uart_off = [], 0   # (virtual seconds, line)
        self.uart_path = out / "uart.log"
        self.parts, self.models = {}, {}

    # --- engine time and output ---
    def _read_uart(self):
        if not self.uart_path.exists():
            return
        with open(self.uart_path, "rb") as f:
            f.seek(self._uart_off)
            data = f.read()
        nl = data.rfind(b"\n")
        if nl < 0:
            return
        self._uart_off += nl + 1
        for line in data[: nl + 1].decode(errors="replace").splitlines():
            self.uart.append((round(self.vt, 3), line.rstrip("\r")))

    def advance(self, dt: float):
        while dt > 1e-9:
            d = min(QUANTUM, dt)
            self.engine.run_for(d)
            self.vt += d
            dt -= d
            self._read_uart()

    # --- setup ---
    def start(self):
        for p in self.board.get("parts", []):
            m = model.load(p["model"])
            for k, v in (p.get("set") or {}).items():
                m.set_input(k, v)
            self.models[p["name"]] = m
            self.parts[p["name"]] = ModelServer(m, p["address"], lambda: round(self.vt, 3))
        self.engine = Renode(self.exe, self.out / "renode.log")
        e = self.engine
        try:
            self.engine_version = e.cmd("version").splitlines()[0]
        except (EngineError, IndexError):
            self.engine_version = "renode"
        e.cmd(f"include @{SOCKET_I2C}")
        e.cmd('mach create "tezgah"')
        e.cmd(f"machine LoadPlatformDescription @{self.board['platform']}")
        for p in self.board.get("parts", []):
            srv = self.parts[p["name"]]
            e.cmd(f'machine LoadPlatformDescriptionFromString "{p["name"]}: I2C.TezgahSocketI2C @ {p["bus"]} '
                  f'{p["address"]:#x} {{ port: {srv.port}; readAhead: 32 }}"')
        firmware = (self.base / self.sc["firmware"]).resolve()
        if not firmware.exists():
            raise EngineError(f"firmware not found: {firmware} (build it first)")
        e.cmd(f"sysbus LoadELF @{firmware}")
        if self.uart_path.exists():
            self.uart_path.unlink()
        e.cmd(f"sysbus.{self.board['uart']} CreateFileBackend @{self.uart_path} true")

    # --- steps ---
    def _expect(self, e: dict, mark: int, tmark: int):
        """Returns (found, detail) for an expectation over output since the step started."""
        if "uart" in e:
            rx = re.compile(e["uart"])
            for at, line in self.uart[mark:]:
                if rx.search(line):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "i2c" in e:
            spec = e["i2c"]
            srv = self.parts[spec["device"]]
            want = "W %02X " % srv.address + " ".join(f"{b:02X}" for b in spec["write"])
            for at, line in srv.trace if spec.get("any_time", True) else srv.trace[tmark:]:
                if line == want or line.startswith(want + " "):
                    return True, {"at_s": at, "line": line}
            return False, None
        raise ValueError(f"unknown expectation: {e}")

    def _hint(self, e: dict) -> str:
        fatal = [l for _, l in self.uart if l.startswith("[F]")]
        if fatal:
            return f"the firmware stopped with a fatal error: {fatal[-1]}"
        if "uart" in e:
            if not self.uart:
                return f"no output on {self.board['uart']}: the firmware did not start, or it logs on another UART"
            return f"pattern {e['uart']!r} not seen; last line: {self.uart[-1][1]!r}"
        if "i2c" in e:
            srv = self.parts[e["i2c"]["device"]]
            writes = sorted({l for _, l in srv.trace if l.startswith("W ")})
            return "writes seen: " + ("; ".join(writes) if writes else "none (the firmware never wrote to this device)")
        return ""

    def steps(self) -> list:
        results, failed = [], False
        for n, st in enumerate(self.sc.get("steps", []), 1):
            r = {"n": n}
            if failed:
                r.update(step=_describe(st), result="skipped")
                results.append(r)
                continue
            if "at" in st:
                target = seconds(st["at"])
                if target > self.vt:
                    self.advance(target - self.vt)
            if "set" in st:
                for part, inputs in st["set"].items():
                    for k, v in inputs.items():
                        self.parts[part].set_input(k, v)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "expect" in st:
                e = st["expect"]
                start = self.vt
                within = seconds(e.get("within", self.timeout - self.vt))
                mark = len(self.uart) if e.get("new", True) else 0
                tmark = {k: len(s.trace) for k, s in self.parts.items()}
                tm = tmark.get(e.get("i2c", {}).get("device"), 0)
                while True:
                    ok, detail = self._expect(e, mark, tm)
                    if ok:
                        r.update(step=_describe(st), result="pass", **detail)
                        break
                    if self.vt - start >= within - 1e-9 or self.vt >= self.timeout - 1e-9:
                        r.update(step=_describe(st), result="fail", at_s=round(self.vt, 3),
                                 seen=[l for _, l in self.uart[mark:]][-5:], hint=self._hint(e))
                        failed = True
                        break
                    self.advance(QUANTUM)
            results.append(r)
        return results


def _describe(st: dict) -> str:
    if "expect" in st:
        e = st["expect"]
        if "uart" in e:
            return f"uart /{e['uart']}/" + (f" within {e['within']}" if "within" in e else "")
        if "i2c" in e:
            return f"i2c {e['i2c']['device']} write " + " ".join(f"{b:02X}" for b in e["i2c"]["write"])
    if "set" in st:
        return "set " + ", ".join(f"{p}.{k}={v}" for p, kv in st["set"].items() for k, v in kv.items())
    return str(st)


def run(scenario: Path, out: Path, exe: str | None = None) -> dict:
    wall = time.time()
    r = Run(scenario, out, exe)
    report = {"tezgah": __version__, "scenario": str(scenario), "result": "error"}
    try:
        r.start()
        steps = r.steps()
        report.update(result="fail" if any(s["result"] == "fail" for s in steps) else "pass", steps=steps)
    except (EngineError, ValueError, KeyError) as ex:
        report.update(error=str(ex))
    finally:
        if hasattr(r, "engine"):
            r.engine.close()
        r._read_uart()
        for s in r.parts.values():
            s.close()
    report.update(engine=getattr(r, "engine_version", None), board=r.board.get("name"),
                  time_virtual_s=round(r.vt, 3), time_wall_s=round(time.time() - wall, 2),
                  models={k: m.spec.get("version") for k, m in r.models.items()},
                  uart_tail=[l for _, l in r.uart[-5:]])
    with open(out / "trace.log", "w") as f:
        for name, s in r.parts.items():
            for at, line in s.trace:
                f.write(f"{at:8.3f} {name:10s} {line}\n")
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report
