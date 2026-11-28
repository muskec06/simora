"""simora run <scenario.yaml> [--out DIR]: exit 0 pass, 1 fail, 2 error (setup or engine).
simora check <scenario.yaml>: exit 0 if the scenario is valid, 2 with one line per problem.
simora models [--json | --markdown]: the device models and what each simulates (fidelity)."""
import argparse
import json
import sys
from pathlib import Path

from .engines.renode import EngineError
from .runner import run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="simora")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a scenario and write report.json")
    r.add_argument("scenario", type=Path)
    r.add_argument("--out", type=Path, help="output folder (default: .simora/<scenario name> next to it)")
    r.add_argument("--engine-exe", help="engine executable (default: $RENODE or $QEMU_XTENSA)")
    c = sub.add_parser("check", help="check a scenario without running it")
    c.add_argument("scenario", type=Path)
    c.add_argument("--json", action="store_true", help="print the problems as JSON")
    m = sub.add_parser("models", help="list the device models and their fidelity")
    m.add_argument("--json", action="store_true")
    m.add_argument("--markdown", action="store_true", help="the table in docs/models.md")
    a = ap.parse_args(argv)
    if a.cmd == "models":
        from .model import catalog, catalog_markdown
        cat = catalog()
        print(json.dumps(cat, indent=1) if a.json else catalog_markdown(cat))
        return 0
    if a.cmd == "check":
        from .check import check
        _, _, problems = check(a.scenario.resolve())
        if a.json:
            print(json.dumps({"ok": not problems, "problems": problems}))
        else:
            print("\n".join(problems) if problems else f"ok: {a.scenario}")
        return 2 if problems else 0
    out = a.out or a.scenario.resolve().parent / ".simora" / a.scenario.stem
    try:
        report = run(a.scenario, out, a.engine_exe)
    except (EngineError, OSError, ValueError, KeyError) as ex:   # before the run could start
        print(f"error: {ex}", file=sys.stderr)
        return 2
    print(json.dumps({k: report[k] for k in ("result", "time_virtual_s", "time_wall_s") if k in report}))
    for s in report.get("steps", []):
        mark = {"pass": "ok  ", "fail": "FAIL", "done": "    ", "skipped": "skip"}[s["result"]]
        print(f"{mark} {s['n']:2d} {s['step']}" + (f"  @{s['at_s']} s" if "at_s" in s else ""))
        if s["result"] == "fail":
            print(f"          hint: {s['hint']}")
    if report["result"] == "error":
        for p in report.get("problems") or [report.get("error")]:
            print("error:", p, file=sys.stderr)
    print(f"report: {out / 'report.json'}")
    return {"pass": 0, "fail": 1}.get(report["result"], 2)


if __name__ == "__main__":
    sys.exit(main())
