# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The `sim` evidence of every driver in verino-drivers: checks it, and records it from runs.

Check: for each drivers/<name>/library.json with verino.level == "sim", every verino.sim[] entry names an example
(Verino examples/<example> or Simora spikes/<example>) that uses the driver, every model it lists exists in
models/, and the entry is one of
  scenario   sim/<scenario>.yaml with its `-fail` twin (run by checks/verino_examples.py), or
  checklist  true: hwcheck.yaml with sim/run.json and the broken app of sim/run-fail.json (checks/hwcheck_sim.py)

    python3 checks/driver_evidence.py                                             # check
    python3 checks/driver_evidence.py record DRIVER[,DRIVER] SCENARIO.yaml ...    # run each with its twin, record
VERINO_DIR and VERINO_DRIVERS_DIR default to the checkouts next to this one. A record is written only when the
scenario passes and its twin fails; `hwcheck_sim.py --record` does the same for checklists.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERINO = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino")).resolve()
DRIVERS = Path(os.environ.get("VERINO_DRIVERS_DIR", ROOT.parent / "verino-drivers")).resolve()


def check(drivers: Path, verino: Path) -> list:
    problems = []
    for lib in sorted(drivers.glob("drivers/*/library.json")):
        name = lib.parent.name
        v = json.loads(lib.read_text()).get("verino", {})
        if v.get("level") != "sim":
            continue
        entries = v.get("sim") or []
        if not entries:
            problems.append(f"{name}: level sim without sim evidence")
        for e in entries:
            ex = e.get("example", "")
            base = next((b for b in (verino / "examples" / ex, ROOT / "spikes" / ex) if b.is_dir()), None)
            if base is None:
                problems.append(f"{name}: example {ex!r} not found")
                continue
            if e.get("checklist"):
                need = [base / "hwcheck.yaml", base / "sim" / "run.json", base / "sim" / "run-fail.json"]
            else:
                sc = base / "sim" / e.get("scenario", "")
                need = [sc, sc.with_name(sc.stem + "-fail.yaml")]
            problems += [f"{name}: {f.relative_to(base.parent.parent)} missing" for f in need if not f.is_file()]
            ini = base / "platformio.ini"
            if ini.is_file() and f"/{name}" not in ini.read_text() and name != "ws2812":
                problems.append(f"{name}: not in {ex}/platformio.ini")
            for m in e.get("models", {}):
                if not (ROOT / "models" / f"{m}.yaml").is_file():
                    problems.append(f"{name}: model {m!r} missing")
    return problems


def record(driver: str, entry: dict, drivers: Path = DRIVERS) -> None:
    """Adds the entry to the driver, in place of an older run of the same scenario or checklist."""
    commit = subprocess.run(["git", "-C", str(VERINO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    entry = {**entry, "verino": commit.stdout.strip(), "date": time.strftime("%Y-%m-%d")}
    f = drivers / "drivers" / driver / "library.json"
    lib = json.loads(f.read_text())
    have = lib["verino"].setdefault("sim", [])

    def key(x):
        return x.get("example"), x.get("board"), x.get("scenario"), x.get("checklist")
    at = next((i for i, x in enumerate(have) if key(x) == key(entry)), len(have))
    have[at:at + 1] = [entry]
    f.write_text(json.dumps(lib, indent=2) + "\n")


def run(scenario: Path) -> dict:
    out = Path(tempfile.mkdtemp(prefix="simora-evidence-"))
    subprocess.run([sys.executable, "-m", "simora", "run", str(scenario), "--out", str(out)], cwd=ROOT,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return json.loads((out / "report.json").read_text())


def record_scenarios(names: list, scenarios: list) -> int:
    bad = 0
    for sc in (Path(s).resolve() for s in scenarios):
        good, twin = run(sc), run(sc.with_name(sc.stem + "-fail.yaml"))
        ok = good["result"] == "pass" and twin["result"] == "fail"
        print(f"{'ok  ' if ok else 'FAIL'} {sc.parent.parent.name}/{sc.stem}: {good['result']}, twin {twin['result']}")
        bad += not ok
        for n in names if ok else ():
            record(n, {"engine": good["engine"].split(",")[0].strip(), "board": good.get("board"), "scenario": sc.name,
                       "simora": good["simora"], "models": good.get("models", {}), "example": sc.parent.parent.name})
    return 1 if bad else 0


def main() -> int:
    if sys.argv[1:2] == ["record"]:
        return record_scenarios(sys.argv[2].split(","), sys.argv[3:])
    problems = check(DRIVERS, VERINO)
    for p in problems:
        print("FAIL", p)
    print("driver evidence:", "FAIL" if problems else "ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
