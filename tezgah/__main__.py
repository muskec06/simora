"""tezgah run <scenario.yaml> [--out DIR]: exit 0 pass, 1 fail, 2 error (setup or engine)."""
import argparse
import json
import sys
from pathlib import Path

from .engines.renode import EngineError
from .runner import run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tezgah")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a scenario and write report.json")
    r.add_argument("scenario", type=Path)
    r.add_argument("--out", type=Path, help="output folder (default: .tezgah/<scenario name> next to it)")
    r.add_argument("--engine-exe", help="engine executable (default: $RENODE or $QEMU_XTENSA)")
    a = ap.parse_args(argv)
    out = a.out or a.scenario.resolve().parent / ".tezgah" / a.scenario.stem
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
        print("error:", report.get("error"), file=sys.stderr)
    print(f"report: {out / 'report.json'}")
    return {"pass": 0, "fail": 1}.get(report["result"], 2)


if __name__ == "__main__":
    sys.exit(main())
