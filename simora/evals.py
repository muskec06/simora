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
    return [t for t in tasks if not ids or t["id"] in ids]


class Check:
    """Runs a task's checks on a bench whose session the model left running."""

    def __init__(self, bench, parts: list):
        self.bench, self.parts, self.log = bench, parts, []
        self.mark = 0

    @property
    def sess(self):
        return self.bench.sess

    def _serial(self, since_mark=True):
        lines = [line for _, line in self.sess.run.uart]
        return lines[self.mark:] if since_mark else lines

    def find(self, sel: dict) -> list:
        """Part names matching {type: ..} (gpio parts, the board's own last) or {model: ..} (sensors)."""
        if "type" in sel:   # the model's own parts; the board's (its LED, its KEY) only when it added none
            gs = [g for g in self.sess.gpio.values() if g["type"] == sel["type"]]
            mine = {p.get("name") for p in self.parts}   # the session drops the wiring's "onboard" flag
            own = [g["name"] for g in gs if g["name"] in mine]
            return own or [g["name"] for g in gs]
        return [p["name"] for p in self.sess.hello()["parts"] if p["model"] == sel["model"]]

    def on(self, name: str):
        from .gpioparts import from_pin
        g = self.sess.gpio[name]
        level = self.sess.run.pin_level.get(g["pin"])
        return None if level is None else from_pin(g, level).get("on")

    async def wait(self, s: float):
        await self.bench.wait_vt(float(s))

    @staticmethod
    def what(sel: dict) -> str:
        return sel.get("type") or sel.get("model")

    @staticmethod
    def word(state) -> str:
        return {True: "on", False: "off", None: "not driven"}[state]

    async def step(self, c: dict) -> tuple:
        if not self.sess or not self.bench.thread.is_alive():
            return False, "no session running"
        if "wait" in c:
            await self.wait(c["wait"])
            return True, f"ran {c['wait']} s"
        if "has" in c:
            names = self.find(c["has"])
            return bool(names), f"has a {self.what(c['has'])}: {', '.join(names)}" if names else f"no {self.what(c['has'])} part"
        if "input" in c:
            names = self.find(c["input"])
            if not names:
                return False, f"no {self.what(c['input'])} part to drive"
            self.mark = len(self.sess.run.uart)
            for n in names[:1]:
                self.sess.part(n, c["input"]["value"])
            await self.wait(c.get("then", 0.5))
            return True, f"set {names[0]} ({self.what(c['input'])}) to {c['input']['value']}"
        if "set" in c:
            names = self.find(c["set"])
            if not names:
                return False, f"no {self.what(c['set'])} sensor"
            self.mark = len(self.sess.run.uart)
            self.sess.set(names[0], c["set"]["input"], c["set"]["value"])
            await self.wait(c.get("then", 2.0))
            return True, f"set {names[0]} {c['set']['input']} to {c['set']['value']}"
        if "is_on" in c or "is_off" in c:
            sel = c.get("is_on") or c.get("is_off")
            want = "is_on" in c
            names = self.find(sel)
            states = {n: self.on(n) for n in names}
            ok = any(s is want for s in states.values())
            now = ", ".join(f"{n} {self.word(s)}" for n, s in states.items()) or "none"
            return ok, f"{sel['type']} should be {'on' if want else 'off'}: {now}"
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
        if "http" in c:   # {http: {path, reply, status}}: a browser's request to the device's server
            return await self.http(c["http"])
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

    async def http(self, q: dict) -> tuple:
        import socket
        import threading
        from .runner import _http_parts
        served = getattr(self.sess.run, "served", {}) or {}
        port = q.get("port", 80)
        if port not in served:
            return False, f"the device serves no port {port} (the app starts no web server)"
        box = {}

        def go():
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and "raw" not in box:
                try:
                    with socket.create_connection(("127.0.0.1", served[port]), timeout=5) as s:
                        s.sendall(f"{q.get('method', 'GET')} {q['path']} HTTP/1.0\r\nHost: device\r\n"
                                  "Accept-Encoding: gzip\r\n\r\n".encode())
                        data = b""
                        while chunk := s.recv(4096):
                            data += chunk
                    if data:
                        box["raw"] = data
                except OSError:
                    time.sleep(0.3)
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive():   # the device runs while the request is answered
            await self.wait(0.1)
        if "raw" not in box:
            return False, f"no answer to GET {q['path']} on port {port}"
        head, text, enc = _http_parts(box["raw"])
        status = int(head.split(" ", 2)[1]) if head.startswith("HTTP/") else 0
        want = q.get("status", 200)
        if status != want:
            return False, f"GET {q['path']}: status {status}, expected {want}"
        if "reply" in q and not re.search(q["reply"], text, re.I | re.S):
            return False, f"GET {q['path']}: no /{q['reply']}/ in {text[:120]!r}"
        return True, f"GET {q['path']}: {status}{', gzip' if enc == 'gzip' else ''}, {text.strip()[:80]!r}"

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
        if m.get("t") in self.KEEP:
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
            built.update(board=board, app=app_cpp, parts=parts)
        return res
    bench.tool_build_and_run = tracked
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
    if bench.sess and built:
        checks = await Check(bench, built["parts"]).run(task["checks"])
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
    results = []
    for model in models:
        for task in tasks:
            spent = sum(r["cost_usd"] or 0 for r in results)
            if max_cost is not None and spent >= max_cost:
                say(f"stopped: ${spent:.2f} spent, the limit is ${max_cost:.2f} (--max-cost)")
                return _write(out, results, tasks)
            mid = getattr(model, "id", "model")
            say(f"{mid} / {task['id']} ...")
            r = await run_task(task, model,
                               out / "work" / f"{mid.replace('/', '_').replace(':', '_')}-{task['id']}", pool)
            (out / "transcripts").mkdir(exist_ok=True)
            (out / "transcripts" / f"{r['model'].replace('/', '_').replace(':', '_')}-{task['id']}.json").write_text(json.dumps(r, indent=1))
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
           "tasks": [{"id": t["id"], "title": t["title"], "board": t["board"], "prompt": t["prompt"].strip()} for t in tasks],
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
        results = []

        async def go():
            for t in tasks:
                for which in ("reference", "broken"):
                    r = await run_task(t, scripted_build(t, which), out / "work" / f"{which}-{t['id']}", pool)
                    want = which == "reference"
                    ok = r["pass"] == want
                    results.append(ok)
                    print(f"{'ok ' if ok else 'BAD'} {t['id']} {which}: pass={r['pass']} score={r['score']}"
                          + ("" if ok else "\n    " + "\n    ".join(f"{'+' if c['ok'] else '-'} {c['detail']}" for c in r["checks"])
                             + ("" if r["built"] else f"\n    not built: {[m for m in r['transcript'] if m.get('t') == 'build'][-1:]}")), flush=True)
        asyncio.run(go())
        print(f"selftest: {sum(results)}/{len(results)} as expected")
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
    doc = asyncio.run(run_all(models, tasks, out, pool, max_cost=args.max_cost))
    print("\nmodel                         pass  score   time s   cost $  calls  failed builds")
    for s in doc["summary"]:
        print(f"{s['model']:<28} {s['passed']:>2}/{s['tasks']:<2} {s['score']:>5} {s['seconds']:>8} {s['cost_usd']:>8} {s['calls']:>6} {s['build_failures']:>6}")
    print(f"\nresults: {out / 'results.json'}")
    return 0
