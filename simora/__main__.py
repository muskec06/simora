# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""simora run <scenario.yaml> [--out DIR]: exit 0 pass, 1 fail, 2 error (setup or engine).
simora init [folder | file.elf]: a first scenario for a project of your own, and its twin (simora/init.py).
simora check <scenario.yaml>: exit 0 if the scenario is valid, 2 with one line per problem.
simora setup, simora doctor: the simulators on this computer (simora/install.py).
simora models [--json | --markdown]: the device models and what each simulates (fidelity)."""
import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .engines.renode import EngineError
from .runner import run


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "tool":   # the assistant's tools for agents outside the workbench (simora/toolcli.py)
        from .toolcli import main as tool_main
        return tool_main(argv[1:])
    if argv and argv[0] == "subeval":   # a model under test as a coding subagent (simora/subeval.py)
        from .subeval import main as subeval_main
        return subeval_main(argv[1:])
    ap = argparse.ArgumentParser(prog="simora")
    ap.add_argument("--version", action="version", version=f"simora {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="from your own project folder or ELF file to a first scenario that runs (docs/init.md)")
    i.add_argument("path", nargs="?", type=Path, default=Path("."), help="a PlatformIO, ESP-IDF or CubeMX folder, or an ELF file (default: this folder)")
    i.add_argument("-e", "--env", help="PlatformIO environment (default: the project's first default); writes sim/scenario-<env>.yaml")
    i.add_argument("--board", metavar="CHIP", help="the chip, when the project does not say it or Simora lacks it: STM32F411CE, esp32c3, nRF52840")
    su = sub.add_parser("setup", help="bring the simulators into Simora's cache folder (docs/start.md)")
    su.add_argument("--qemu", metavar="WHERE", help="the ready-made QEMU for the ESP32, S3 and C3: its archive, or the folder or address that holds it and its .sha256 file")
    su.add_argument("--esp-emu", action="store_true", help="also Espressif's esp-emulator, from Espressif's release page: a closed program under Espressif's terms (ESP32-C5, C6, Wi-Fi, BLE)")
    su.add_argument("--only-esp-emu", action="store_true", help="that one and nothing else")
    dc = sub.add_parser("docs", help="the pages that messages speak of: simora docs limits")
    dc.add_argument("page", nargs="?", help="start, init, limits ...; without it, their names")
    sub.add_parser("doctor", help="which simulators are there, what is missing and how to get it")
    r = sub.add_parser("run", help="run a scenario and write report.json")
    r.add_argument("scenario", type=Path)
    r.add_argument("--out", type=Path, help="output folder (default: .simora/<scenario name> next to it)")
    r.add_argument("--engine-exe", help="engine executable (default: $RENODE or $QEMU_XTENSA)")
    r.add_argument("--junit", type=Path, help="also write JUnit XML here (a case per step)")
    r.add_argument("--gdb", type=int, metavar="PORT", help="open the engine's GDB server on 127.0.0.1:PORT and "
                   "wait for a debugger before the firmware starts (docs/debugging.md)")
    st = sub.add_parser("stress", help="unplug and disturb every bus part and cut the power: how does the firmware take it (docs/stress.md)")
    st.add_argument("scenario", type=Path, help="a passing scenario that brings the app to its normal work")
    st.add_argument("--window", type=float, default=4.0, metavar="S", help="virtual seconds to watch each time (default 4): longer than two rounds of the app's slowest line")
    st.add_argument("--out", type=Path, help="output folder (default: .simora/<scenario name>-stress next to it)")
    st.add_argument("--engine-exe", help="engine executable")
    st.add_argument("--json", action="store_true", help="print stress.json")
    r.add_argument("--coverage", action="store_true", help="report which functions and lines of the app never ran (QEMU and Renode)")
    r.add_argument("--lcov", type=Path, metavar="FILE", help="also write the lines as an lcov tracefile (firmware built with -g)")
    cov = sub.add_parser("coverage", help="which functions no run reached, from the reports of several runs of one firmware")
    cov.add_argument("reports", nargs="+", type=Path, help="report.json files of runs with coverage")
    cov.add_argument("--min", type=float, default=0, metavar="PERCENT", help="exit 1 when fewer functions ran")
    cov.add_argument("--json", action="store_true")
    cov.add_argument("--lcov", type=Path, metavar="FILE", help="write the lines as an lcov tracefile")
    r.add_argument("--late", metavar="TIME", help="power the board up so much later than the scenario starts (200ms): a scenario with enough room in its waits still passes")
    c = sub.add_parser("check", help="check a scenario without running it")
    c.add_argument("scenario", type=Path)
    c.add_argument("--json", action="store_true", help="print the problems as JSON")
    m = sub.add_parser("models", help="list the device models and their fidelity; with a name: how it is written in a scenario")
    m.add_argument("name", nargs="?", help="one model, e.g. bme280")
    m.add_argument("--json", action="store_true")
    m.add_argument("--markdown", action="store_true", help="the table in docs/models.md")
    lv = sub.add_parser("live", help="run a session file in real time and record its state events (session.jsonl)")
    lv.add_argument("session", type=Path)
    lv.add_argument("--seconds", type=float, default=5.0, help="virtual seconds to run (default 5)")
    lv.add_argument("--watch", default="", help="pins to stream, comma separated (GPIO2,PA5)")
    lv.add_argument("--set", action="append", default=[], metavar="AT:PART.INPUT=VALUE",
                    help="change a sensor input at a virtual time, e.g. 2:sht.temperature_c=30")
    lv.add_argument("--drive", action="append", default=[], metavar="AT:PIN=LEVEL",
                    help="drive a pin at a virtual time, e.g. 5:GPIO0=0")
    lv.add_argument("--out", type=Path)
    mc = sub.add_parser("mcp", help="local MCP server on stdio for a coding agent (simora/mcp.py)")
    mc.add_argument("--work", type=Path, help="working folder for builds and sessions (default ~/.cache/simora/mcp)")
    bm = sub.add_parser("bom", help="parts and wiring list for a workbench board and its parts (CSV, Markdown)")
    bm.add_argument("board", help="workbench board id, e.g. esp32c3, blackpill")
    bm.add_argument("parts", help='parts as JSON ([{"name": "lamp", "type": "led"}, ...]) or @file '
                                  '(a list, or an object with "parts", like a spike\'s sim/run.json)')
    bm.add_argument("--out", type=Path, help="write BOM.csv, wiring.csv and WIRING.md into this folder")
    bm.add_argument("--title", default="", help="title of WIRING.md")
    sv = sub.add_parser("serve", help="WebSocket server: one live session per connection (127.0.0.1)")
    sv.add_argument("session", type=Path)
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--watch", default="")
    sv.add_argument("--max-sessions", type=int, default=4, help="sessions at once (default 4); more get 'busy'")
    sv.add_argument("--max-minutes", type=float, default=30.0, help="wall minutes a session may run (default 30)")
    sv.add_argument("--paused-minutes", type=float, default=5.0, help="minutes a session may stay paused (default 5)")
    b = sub.add_parser("build", help="build a firmware project in a reusable build slot (fast rebuilds)")
    b.add_argument("project", type=Path)
    b.add_argument("-e", "--env", required=True)
    b.add_argument("--root", type=Path, help="slot directory (default ~/.cache/simora/builds)")
    b.add_argument("--slots", type=int, default=2, help="slots per env (default 2)")
    b.add_argument("--out", type=Path, help="copy the firmware files here")
    b.add_argument("--prewarm", action="store_true", help="build the project into every empty slot of the env")
    b.add_argument("--base", action="store_true", help="build src/ and include/ in Simora's build base (all drivers)")
    wb = sub.add_parser("app", help="workbench: edit, build and run firmware live in the browser (127.0.0.1)")
    wb.add_argument("--port", type=int, default=8765)
    wb.add_argument("--max-sessions", type=int, default=4)
    wb.add_argument("--slots", type=int, default=2, help="build slots per board (default 2)")
    wb.add_argument("--project", type=Path, metavar="PATH", help="show your own project (a PlatformIO, ESP-IDF or CubeMX folder, or an ELF file) instead of the "
                    "workbench's; its build scripts run on this computer (docs/init.md)")
    wb.add_argument("-e", "--env", help="with --project: the PlatformIO environment")
    wb.add_argument("--board", metavar="CHIP", help="with --project: the chip, as for `simora init`")
    wb.add_argument("--no-warm", action="store_true", help="do not build the shown board's starter project in the background")
    wm = sub.add_parser("warm", help="build the workbench's starter projects ahead, so that a first Build & run takes seconds")
    wm.add_argument("boards", nargs="*", help="workbench board ids, or all (default: the board the page opens with)")
    wm.add_argument("--examples", action="store_true", help="the boards' example projects too")
    ev = sub.add_parser("eval", help="the workbench assistant on a task set, per model, graded by the simulator")
    ev.add_argument("--models", help="comma-separated model ids (default: every model with a key); see --list")
    ev.add_argument("--tasks", help="comma-separated task ids or levels (basic, hard; default: all)")
    ev.add_argument("--out", default="eval-results", help="folder for results.json and transcripts")
    ev.add_argument("--selftest", action="store_true", help="no model: each task's reference app must pass, its broken app fail")
    ev.add_argument("--list", action="store_true", help="list models and tasks")
    ev.add_argument("--set", help="a named model set instead of --models (affordable: low-priced tool-calling models on OpenRouter)")
    ev.add_argument("--max-cost", type=float, default=3.0, help="stop starting runs once this many USD are spent (default 3)")
    ev.add_argument("--repeat", type=int, default=1, help="run every task this many times per model (models vary run to run)")
    ev.add_argument("--junit", type=Path, help="also write JUnit XML here (a case per task and model)")
    a = ap.parse_args(argv)
    if a.cmd == "init":
        from .init import main as init_main
        return init_main(a.path, a.env, a.board)
    if a.cmd == "setup":
        from .install import setup
        return setup(a.qemu, a.esp_emu, a.only_esp_emu)
    if a.cmd == "docs":
        from .install import docs
        return docs(a.page)
    if a.cmd == "doctor":
        from .install import doctor
        return doctor()
    if a.cmd == "eval":
        from . import evals
        if a.list:
            from .agent import MODELS, PROVIDERS
            import os
            for k, m in MODELS.items():
                print(f"{k:<24} {m['label']:<34} ${m['price'][0]:g}/${m['price'][1]:g} {PROVIDERS[m['provider']]['key']}"
                      f"{'' if os.environ.get(PROVIDERS[m['provider']]['key']) else '  (no key)'}{'  [' + m['set'] + ']' if m.get('set') else ''}")
            print()
            for t in evals.load_tasks():
                print(f"{t['id']:<16} {t['board']:<10} {t['title']}")
            return 0
        return evals.main(a)
    if a.cmd == "warm":
        from .appboards import BOARDS
        from .build import warm
        bad = [b for b in a.boards if b != "all" and b not in BOARDS]
        if bad:
            ap.error(f"unknown board {bad[0]}; boards: {', '.join(BOARDS)}")
        return 1 if warm(list(BOARDS) if "all" in a.boards else a.boards or [next(iter(BOARDS))], a.examples) else 0
    if a.cmd == "app":
        from .app import run_app
        from .serve import Limits
        own = None
        if a.project:
            from .init import Stop
            from .ownproject import OwnProject
            try:
                own = OwnProject(a.project, a.env, a.board)
                print("running it for a moment to see which pins it sets up")
                own.first_look()
            except (Stop, ValueError) as ex:
                print(f"error: {ex}", file=sys.stderr)
                return 2
        elif a.env or a.board:
            ap.error("--env and --board belong to --project")
        run_app(a.port, Limits(a.max_sessions), slots=a.slots, warm=not (a.no_warm or own), own=own)
        return 0
    if a.cmd == "build":
        from .build import main_build
        from .build import BASE
        return main_build(a.project, a.env, a.root, a.slots, a.out, a.prewarm, BASE if a.base else None)
    if a.cmd == "serve":
        from .serve import Limits, serve
        serve(a.session, a.port, [w for w in a.watch.split(",") if w],
              limits=Limits(a.max_sessions, a.max_minutes * 60, a.paused_minutes * 60))
        return 0
    if a.cmd == "live":
        return _live(a)
    if a.cmd == "bom":
        import json as json_
        from . import bom
        text = Path(a.parts[1:]).read_text() if a.parts.startswith("@") else a.parts
        spec = json_.loads(text)
        parts = spec.get("parts", []) if isinstance(spec, dict) else spec
        try:
            b = bom.bill(a.board, parts)
        except (KeyError, ValueError) as ex:
            print(f"error: {ex}", file=sys.stderr)
            return 2
        if a.out:
            a.out.mkdir(parents=True, exist_ok=True)
            (a.out / "BOM.csv").write_text(bom.items_csv(b))
            (a.out / "wiring.csv").write_text(bom.wires_csv(b))
            (a.out / "WIRING.md").write_text(bom.markdown(b, a.title))
            print(f"wrote {a.out}/BOM.csv, wiring.csv, WIRING.md ({len(b['items'])} items, {len(b['wires'])} wires)")
        else:
            print(bom.markdown(b, a.title), end="")
        return 0
    if a.cmd == "mcp":
        from .mcp import main as mcp_main
        return mcp_main(a.work)
    if a.cmd == "models":
        from .model import catalog, catalog_markdown, describe
        if a.name:
            try:
                print(describe(a.name))
            except KeyError as e:
                print(f"error: {e.args[0]}", file=sys.stderr)
                return 2
            return 0
        cat = catalog()
        print(json.dumps(cat, indent=1) if a.json else catalog_markdown(cat))
        return 0
    if a.cmd == "stress":
        from .stress import stress, text
        out = a.out or a.scenario.resolve().parent / ".simora" / (a.scenario.stem + "-stress")
        res = stress(a.scenario, out, a.engine_exe, a.window, say=lambda w: print(f"... {w}", file=sys.stderr))
        print(json.dumps(res, indent=1) if a.json else text(res))
        return {"pass": 0, "warning": 0, "fail": 1}.get(res["result"], 2)
    if a.cmd == "check":
        from .check import check
        _, _, problems = check(a.scenario.resolve())
        if a.json:
            print(json.dumps({"ok": not problems, "problems": problems}))
        else:
            print("\n".join(problems) if problems else f"ok: {a.scenario}")
            if not problems:
                from .margins import last_run
                for line in last_run(a.scenario.resolve()):
                    print(f"note: {line}")
        return 2 if problems else 0
    if a.cmd == "coverage":
        from .coverage import main as coverage_main
        return coverage_main(a.reports, a.min, a.json, a.lcov)
    if getattr(a, "coverage", False) or getattr(a, "lcov", None):
        import os as os_
        os_.environ["SIMORA_COVERAGE"] = "1"   # runstart.py reads it
    if getattr(a, "late", None):
        import os as os_
        os_.environ["SIMORA_LATE"] = a.late   # runner.py reads it
    if getattr(a, "gdb", None):
        import os as os_   # main() imports os locally further down
        os_.environ["SIMORA_GDB"] = str(a.gdb)   # the engines read it (qemu.py, renode.py)
    out = a.out or a.scenario.resolve().parent / ".simora" / a.scenario.stem
    try:
        report = run(a.scenario, out, a.engine_exe)
    except (EngineError, OSError, ValueError, KeyError) as ex:   # before the run could start
        print(f"error: {ex}", file=sys.stderr)
        return 2
    if a.junit:
        from .junit import from_report
        from_report(report, a.junit)
    print(json.dumps({k: report[k] for k in ("result", "time_virtual_s", "time_wall_s") if k in report}))
    for s in report.get("steps", []):
        mark = {"pass": "ok  ", "fail": "FAIL", "done": "    ", "skipped": "skip"}[s["result"]]
        print(f"{mark} {s['n']:2d} {s['step']}" + (f"  @{s['at_s']} s" if "at_s" in s else ""))
        if s["result"] == "fail":
            print(f"          hint: {s['hint']}")
    for part, why in report.get("early_reads", {}).items():
        print(f"note: {part} {why}")
    if note := report.get("clock", {}).get("note"):
        print(f"clock: {note}")
    if report.get("power_wrong"):
        print(f"power: {report['power_wrong']}")
    if b := report.get("battery"):
        print(f"current: {b['average_ma']:g} mA on average, estimated from data sheets" + (f"; the battery lasts {b['days']:g} days" if "days" in b else ""))
        print("  " + ", ".join(f"{s['what']} {s['ma']:g} mA ({s['percent']:g} %)" for s in b["shares"][:5]) + (f"; not known: {', '.join(b['not_known'])}" if "not_known" in b else ""))
    if s := report.get("stacks"):
        print(f"stacks: the fullest, {s[0]['stack']}, still has {s[0]['left']} bytes" + (f" of {s[0]['size']}" if "size" in s[0] else "") + " free")
    if report.get("stack_wrong"):
        print(f"stacks: {report['stack_wrong']}")
    if (h := report.get("heap")) and h["lost_per_hour"] and not report.get("heap_wrong"):
        print(f"heap: {h['lost_per_hour']} bytes an hour do not come back, {h['in_use']} in use at the end")
    if c := report.get("coverage"):
        from .coverage import text as coverage_text, write_lcov
        print(coverage_text(c))
        if a.lcov and (why := write_lcov(c, a.lcov)):
            print(f"error: {why}", file=sys.stderr)
            return 2
    if report.get("coverage_wrong"):
        print(f"coverage: {report['coverage_wrong']}")
    if report.get("heap_wrong"):
        print(f"heap: {report['heap_wrong']}")
    if report.get("battery_wrong"):
        print(f"battery: {report['battery_wrong']}")
    if report.get("flash_life"):
        print(f"flash: {report['flash_life']}")
    for early in report.get("too_early") or []:   # board.timing: warn
        print(f"timing: {early}")
    pf = report.get("proof") or {}
    if pf and not pf.get("proven"):   # the verdict stands; this says what it cannot vouch for
        why = ([f"lenient: {', '.join(pf['lenient'])}"] if pf.get("lenient") else []) + \
              ([f"too early for a real part: {', '.join(pf['too_early'])}"] if pf.get("too_early") else []) + \
              ([f"no twin-checked model: {', '.join(f'{k} ({v})' for k, v in pf['unchecked'].items())}"]
               if pf.get("unchecked") else [])
        print("not proven: " + "; ".join(why))
    if report["result"] == "error":
        for p in report.get("problems") or [report.get("error")]:
            print("error:", p, file=sys.stderr)
    print(f"report: {out / 'report.json'}")
    return {"pass": 0, "fail": 1}.get(report["result"], 2)


def _live(a) -> int:
    from .live import LiveSession
    out = a.out or a.session.resolve().parent / ".simora" / f"live-{a.session.stem}"
    sess = LiveSession(a.session.resolve(), out, watch=[w for w in a.watch.split(",") if w])
    plan = []
    for item in a.set:
        at, rest = item.split(":", 1)
        target, value = rest.split("=", 1)
        part, name = target.split(".", 1)
        plan.append((float(at), "set", (part, name, value)))
    for item in a.drive:
        at, rest = item.split(":", 1)
        pin, level = rest.split("=", 1)
        plan.append((float(at), "drive", (pin, int(level))))

    def feed(msg):
        if msg["t"] == "tick":
            while plan and plan[0][0] <= msg["vt"] + 1e-9:
                _, kind, args = plan.pop(0)
                (sess.set if kind == "set" else sess.drive)(*args)
    sess.listeners.append(feed)
    plan.sort(key=lambda x: x[0])
    end = sess.run_forever(max_s=a.seconds)
    print(json.dumps(end))
    print(f"recording: {out / 'session.jsonl'}")
    return 0 if end["reason"] != "error" else 2


if __name__ == "__main__":
    sys.exit(main())
