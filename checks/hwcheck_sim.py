# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Check a spike's board checklist (hwcheck.yaml) against the same firmware in the simulator (plan S3-04c).

For every spike with both `hwcheck.yaml` and `sim/run.json`: build and run the app through the workbench tools
(`simora tool build_and_run`, whose actions play the person at the board: turning the knob, warming the NTC),
write the serial log to `<out>/<spike>.log` and grade it with Verino's `tools/hwcheck.py` (its `evaluate`,
the same code that grades a board's log). Manual items are for the person at the board and are not graded.
A checklist that the simulated firmware cannot pass would fail on the board for the wrong reason. A spike may
also have `sim/run-fail.json` (a broken app, `sim/broken.cpp`) whose log must fail the same checklist. "also" in
run.json names further workbench boards: both files run there too, on the pins the solver picks for that board.

    python checks/hwcheck_sim.py [spike ...]      # default: every spike with both files
    python checks/hwcheck_sim.py --record tm1637  # also write it as `sim` evidence of the checklist's drivers
    python checks/hwcheck_sim.py --board nrf52840_dk [spike ...]   # only this board (where run.json names it)
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

import driver_evidence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from simora import __version__  # noqa: E402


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


def keep(name: str, board: str) -> None:
    from simora.appboards import BOARDS
    spike = ROOT / "spikes" / name
    job = json.loads((spike / "sim" / "run.json").read_text())
    models = {}
    for p in job["parts"]:
        if p.get("model"):
            models[p["model"]] = str(yaml.safe_load((ROOT / "models" / f"{p['model']}.yaml").read_text())["version"])
    for d in yaml.safe_load((spike / "hwcheck.yaml").read_text()).get("drivers") or []:   # none: a check without a driver
        driver_evidence.record(d, {"engine": {"qemu": "QEMU", "esp-emu": "esp-emu", "renode": "Renode"}[BOARDS[board]["board"]["engine"]], "board": board,
                                   "checklist": True, "simora": __version__, "models": models, "example": name})


def jobs_of(name: str) -> list:
    """(spike, board, file, must it pass) for every board of the checklist, with the twin where there is one."""
    sim = ROOT / "spikes" / name / "sim"
    job = json.loads((sim / "run.json").read_text())
    files = [("run.json", True)] + [("run-fail.json", False)] * (sim / "run-fail.json").exists()
    return [(name, board, f, ok) for board in [job["board"], *job.get("also", [])] for f, ok in files]


def one(hw, out: Path, name: str, board: str, run_file: str, should_pass: bool) -> tuple:
    """(label, ok, lines to print)"""
    spike = ROOT / "spikes" / name
    spec = yaml.safe_load((spike / "hwcheck.yaml").read_text())
    label = f"{name} {board}" + ("" if should_pass else " twin")
    job = json.loads((spike / "sim" / run_file).read_text())
    job.pop("also", None)
    jf = out / f"{label.replace(' ', '-')}.json"
    jf.write_text(json.dumps({**job, "board": board}))
    r = subprocess.run([sys.executable, "-m", "simora", "tool", "build_and_run", f"@{jf}",
                        "--work", str(out / f"work-{label.replace(' ', '-')}")], cwd=ROOT, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(ROOT)))
    try:
        answer = json.loads(r.stdout)
    except json.JSONDecodeError:
        answer = {"error": (r.stderr or r.stdout)[-400:]}
    if not answer.get("ok"):
        return label, False, [f"FAIL  {label}: build or run: {str(answer.get('error') or answer)[:300]}"]
    log = "\n".join(serial_of(answer)) + "\n"
    (out / f"{label.replace(' ', '-')}.log").write_text(log)
    checks = hw.evaluate(spec, log)
    bad = [c for c in checks if not c["ok"]]
    ok = not bad if should_pass else bool(bad)
    what = (f"{len(checks) - len(bad)}/{len(checks)} checks, {len(log.splitlines())} lines, "
            f"{len(spec.get('manual', []))} manual items for the board" if should_pass else
            f"fails as it must: {', '.join(c['name'] for c in bad)}" if bad else "passes, but must fail")
    lines = [f"{'ok  ' if ok else 'FAIL'}  {label}: {what}"]
    if should_pass:
        lines += [f"        {c['name']}: {c['detail']} {c['evidence'][:2]}" for c in bad]
    return label, ok, lines


def main():
    hw = hwcheck_module()
    args = [a for a in sys.argv[1:] if a != "--record"]
    only = None
    if "--board" in args:
        i = args.index("--board")
        only = args[i + 1]
        del args[i:i + 2]
    names = args or sorted(p.parent.name for p in ROOT.glob("spikes/*/hwcheck.yaml")
                                   if (p.parent / "sim" / "run.json").exists())
    out = Path(tempfile.mkdtemp(prefix="simora-hwcheck-"))
    jobs = [j for n in names for j in jobs_of(n) if only in (None, j[1])]
    if not jobs:
        sys.exit(f"nothing to run: no checklist names {only or names}")
    good = {}
    with ThreadPoolExecutor(3) as pool:
        for j, (label, ok, lines) in zip(jobs, pool.map(lambda j: one(hw, out, *j), jobs)):
            print("\n".join(lines), flush=True)
            good[j] = (label, ok)
    failed = [label for label, ok in good.values() if not ok]
    if "--record" in sys.argv:
        for n, board in dict.fromkeys(j[:2] for j in jobs):
            runs = [ok for j, (_, ok) in good.items() if j[:2] == (n, board)]
            if len(runs) == 2 and all(runs):
                keep(n, board)
            else:
                print(f"not recorded: {n} {board} (needs a pass and a failing twin)")
    print(f"logs: {out}")
    print("FAIL: " + ", ".join(failed) if failed else "all passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
