# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Check a spike's board checklist (hwcheck.yaml) against the same firmware in the simulator (plan S3-04c).

For every spike with both `hwcheck.yaml` and `sim/run.json`: build and run the app through the workbench tools
(`simora tool build_and_run`, whose actions play the person at the board: turning the knob, warming the NTC),
write the serial log to `<out>/<spike>.log` and grade it with Verino's `tools/hwcheck.py` (its `evaluate`,
the same code that grades a board's log). Manual items are for the person at the board and are not graded.
A checklist that the simulated firmware cannot pass would fail on the board for the wrong reason. A spike may
also have `sim/run-fail.json` (a broken app, `sim/broken.cpp`) whose log must fail the same checklist.

    python checks/hwcheck_sim.py [spike ...]      # default: every spike with both files
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def hwcheck_module():
    verino = Path(os.environ.get("VERINO_DIR") or ROOT.parent / "verino")
    spec = importlib.util.spec_from_file_location("hwcheck", verino / "tools" / "hwcheck.py")
    if not spec or not Path(spec.origin).exists():
        sys.exit(f"Verino's tools/hwcheck.py not found under {verino} (set VERINO_DIR)")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def serial_of(answer: dict) -> list[str]:
    lines = list(answer.get("serial_first_3s", []))
    for a in answer.get("after_actions", []):
        lines += a.get("serial", [])
    return lines


def main():
    hw = hwcheck_module()
    names = sys.argv[1:] or sorted(p.parent.name for p in ROOT.glob("spikes/*/hwcheck.yaml")
                                   if (p.parent / "sim" / "run.json").exists())
    out = Path(tempfile.mkdtemp(prefix="simora-hwcheck-"))
    failed = []
    runs = [(n, "run.json", True) for n in names] + \
           [(n, "run-fail.json", False) for n in names if (ROOT / "spikes" / n / "sim" / "run-fail.json").exists()]
    for name, run_file, should_pass in runs:
        spike = ROOT / "spikes" / name
        spec = yaml.safe_load((spike / "hwcheck.yaml").read_text())
        label = name if should_pass else f"{name} twin"
        r = subprocess.run([sys.executable, "-m", "simora", "tool", "build_and_run", f"@{spike / 'sim' / run_file}",
                            "--work", str(out / "work")], cwd=ROOT, capture_output=True, text=True,
                           env=dict(os.environ, PYTHONPATH=str(ROOT)))
        try:
            answer = json.loads(r.stdout)
        except json.JSONDecodeError:
            answer = {"error": (r.stderr or r.stdout)[-400:]}
        if not answer.get("ok"):
            print(f"FAIL  {label}: build or run: {str(answer.get('error') or answer)[:300]}")
            failed.append(label)
            continue
        log = "\n".join(serial_of(answer)) + "\n"
        (out / f"{label.replace(' ', '-')}.log").write_text(log)
        checks = hw.evaluate(spec, log)
        bad = [c for c in checks if not c["ok"]]
        ok = not bad if should_pass else bool(bad)
        what = (f"{len(checks) - len(bad)}/{len(checks)} checks, {len(log.splitlines())} lines, "
                f"{len(spec.get('manual', []))} manual items for the board" if should_pass else
                f"fails as it must: {', '.join(c['name'] for c in bad)}" if bad else "passes, but must fail")
        print(f"{'ok  ' if ok else 'FAIL'}  {label}: {what}")
        if should_pass:
            for c in bad:
                print(f"        {c['name']}: {c['detail']} {c['evidence'][:2]}")
        if not ok:
            failed.append(label)
    print(f"logs: {out}")
    print("FAIL: " + ", ".join(failed) if failed else "all passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
