# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The `sim` evidence of every driver in verino-drivers: checks it, and records it from runs.

Check: for each drivers/<name>/library.json with verino.level == "sim", every verino.sim[] entry names an example
(Verino examples/<example> or Simora spikes/<example>) that uses the driver, every model it lists exists in
models/, and the entry is one of
  scenario   sim/<scenario>.yaml with its `-fail` twin (run by checks/verino_examples.py), or
  checklist  true: hwcheck.yaml with sim/run.json and the broken app of sim/run-fail.json (checks/hwcheck_sim.py)

    python3 checks/driver_evidence.py                                             # check
    python3 checks/driver_evidence.py record DRIVER[,DRIVER] SCENARIO.yaml ...    # run each with its twin, record
    python3 checks/driver_evidence.py record-all [--board nrf52840] [SPIKE ...]   # every pair of the spikes that already
                                     # are evidence; with --board only the scenarios named scenario-<board>.yaml
    python3 checks/driver_evidence.py matrix                   # which chip families each driver has run on
record-all needs the firmware built (scripts/scenarios.sh <spike>). The matrix asks for the ESP32, the S3, the C3 (riscv),
the C5, the C6, the STM32F4, L4, F7 and H7, two more STM32 families, the nRF52840, the i.MX RT1064 (rt), the Nuvoton M032 (m0) and the SAM D21 (sam) per driver; checks/driver_gaps.yaml holds the reason for each gap.
VERINO_DIR and VERINO_DRIVERS_DIR default to the checkouts next to this one. A record is written only when the
scenario passes and its twin fails; `hwcheck_sim.py --record` does the same for checklists.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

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


FAMILIES = {"xtensa": r"esp32(dev)?", "s3": r"esp32s3", "riscv": r"esp32c3", "c5": r"esp32c5", "c6": r"esp32c6", "f4": r"blackpill|nucleo-f4\d\d\w*", "f1": r"bluepill-f103c8|f103",
            "g0": r"nucleo-g071rb|g071", "g4": r"nucleo-g474re|g474", "c0": r"nucleo-c071rb|c071", "l4": r"nucleo-l4\w+|l476", "f7": r"nucleo-f767zi|f767",
            "h7": r"nucleo-h743zi|h743", "nrf": r"nrf52840", "rt": r"mimxrt1064", "m0": r"numaker-m032se", "sam": r"zero"}
MORE_STM32 = ("c0", "f1", "g0", "g4", "l4", "f7", "h7")


def family(board: str) -> str | None:
    """The chip family of an evidence entry's board: a workbench id or a scenario's "<board>-<example>"."""
    name = (board or "").replace("_", "-")
    return next((f for f, rx in FAMILIES.items() if re.match(rf"({rx})(-|$)", name)), None)


def matrix(drivers: Path = DRIVERS) -> dict:
    """{driver: families its evidence covers}, for the drivers at `sim`."""
    out = {}
    for lib in sorted(drivers.glob("drivers/*/library.json")):
        v = json.loads(lib.read_text()).get("verino", {})
        if v.get("level") == "sim":
            out[lib.parent.name] = {f for e in v.get("sim", []) if (f := family(e.get("board")))}
    return out


def gaps(cover: dict, reasons: dict) -> list:
    """What the matrix lacks without a written reason, and reasons that are no longer needed."""
    out = []
    for name, have in cover.items():
        lack = {f for f in ("xtensa", "s3", "riscv", "c5", "c6", "f4", "l4", "f7", "h7", "nrf", "rt", "m0", "sam") if f not in have}
        if len(have & set(MORE_STM32)) < 2:
            lack.add("more-stm32")
        given = set(reasons.get(name) or {})
        out += [f"{name}: no evidence on {f}" for f in sorted(lack - given)]
        out += [f"{name}: checks/driver_gaps.yaml excuses {f}, but the evidence is there" for f in sorted(given - lack)]
    return out + [f"{n}: in checks/driver_gaps.yaml, but not a driver at sim" for n in sorted(set(reasons) - set(cover))]


def show_matrix() -> int:
    cover = matrix()
    reasons = yaml.safe_load((ROOT / "checks" / "driver_gaps.yaml").read_text()) or {}
    print(f"{'driver':12s} " + " ".join(f"{f:6s}" for f in FAMILIES))
    for name, have in cover.items():
        print(f"{name:12s} " + " ".join(f"{'yes' if f in have else '-':6s}" for f in FAMILIES))
    problems = gaps(cover, reasons)
    for p in problems:
        print("GAP", p)
    excused = sum(len(v) for v in reasons.values())
    print(f"driver matrix: {len(cover)} drivers, {len(problems)} open gaps, {excused} with a reason")
    return 1 if problems else 0


def models_of(sc: Path) -> list:
    return sorted({p["model"] for p in yaml.safe_load(sc.read_text())["board"].get("parts") or [] if p.get("model")})


def record_all(names: list, board: str | None = None) -> int:
    """Runs every scenario pair of the spikes that are evidence already, and records it for the drivers with
    evidence there on the same device models."""
    users = {}   # spike -> {driver: the sets of models its evidence there has}
    for lib in sorted(DRIVERS.glob("drivers/*/library.json")):
        for e in json.loads(lib.read_text()).get("verino", {}).get("sim", []):
            if e.get("scenario") and (ROOT / "spikes" / e["example"]).is_dir():
                users.setdefault(e["example"], {}).setdefault(lib.parent.name, []).append(sorted(e.get("models", {})))
    if set(names) - set(users):
        sys.exit(f"no evidence comes from {', '.join(sorted(set(names) - set(users)))}")
    jobs = []
    for n in names or sorted(users):
        for sc in sorted((ROOT / "spikes" / n / "sim").glob("scenario*.yaml")):
            if sc.stem.endswith("-fail") or not sc.with_name(sc.stem + "-fail.yaml").exists():
                continue
            if board and sc.stem != f"scenario-{board}":
                continue
            drivers = [d for d, sets in users[n].items() if models_of(sc) in sets]
            if drivers:
                jobs.append((drivers, sc))
    if not jobs:
        sys.exit(f"nothing to run for board {board}")
    failed = 0
    with ThreadPoolExecutor(3) as pool:
        for (d, sc), r in zip(jobs, pool.map(lambda j: pair(j[1], j[0]), jobs)):
            failed += keep_pair(d, sc, *r)
    print(f"driver evidence: {len(jobs)} pairs, {failed} failed")
    return 1 if failed else 0


OTHER_CHIPS = re.compile(r"(mcuxpresso|nrf52|numicro|samd21|stm32|freertos|fatfs)")   # backends of Verino that are empty or not built for an Espressif chip


def stale(sc: Path, names: list, verino: Path = VERINO, drivers: Path = DRIVERS) -> str | None:
    """The source file that is newer than the scenario's firmware: evidence names Verino's commit, so the firmware must come from it."""
    scenario = yaml.safe_load(sc.read_text())
    fw = (sc.parent / scenario["firmware"]).resolve()
    espressif = scenario.get("board", {}).get("engine") in ("qemu", "esp-emu")
    if not fw.exists():
        return "no firmware"
    trees = [verino / "src", sc.parent.parent / "src", *(drivers / "drivers" / n / "src" for n in names)]
    files = [f for t in trees for f in t.rglob("*") if f.is_file() and not (espressif and f.parent.name == "backends" and OTHER_CHIPS.match(f.name))]
    last = max(files, key=lambda f: f.stat().st_mtime, default=fw)
    return f"{last.name} is newer" if last.stat().st_mtime > fw.stat().st_mtime else None


def pair(sc: Path, names: list) -> tuple:
    old = stale(sc, names)
    if old:
        sys.exit(f"{sc.parent.parent.name}/{sc.stem}: {old} than the firmware; build it again (delete the firmware if the build leaves it as it is)"
                 if old != "no firmware" else f"{sc.parent.parent.name}/{sc.stem}: no firmware, build it first")
    return run(sc), run(sc.with_name(sc.stem + "-fail.yaml"))


def keep_pair(names: list, sc: Path, good: dict, twin: dict) -> bool:
    """Records a pair that did what it must; True when it did not."""
    ok = good["result"] == "pass" and twin["result"] == "fail"
    print(f"{'ok  ' if ok else 'FAIL'} {sc.parent.parent.name}/{sc.stem}: {good['result']}, twin {twin['result']}", flush=True)
    for n in names if ok else ():
        record(n, {"engine": good["engine"].split(",")[0].strip(), "board": good.get("board"), "scenario": sc.name,
                   "simora": good["simora"], "models": good.get("models", {}), "example": sc.parent.parent.name})
    return not ok


def record_scenarios(names: list, scenarios: list) -> int:
    return 1 if sum(keep_pair(names, sc, *pair(sc, names)) for sc in (Path(x).resolve() for x in scenarios)) else 0


def main() -> int:
    if sys.argv[1:2] == ["record"]:
        return record_scenarios(sys.argv[2].split(","), sys.argv[3:])
    if sys.argv[1:2] == ["record-all"]:
        args = sys.argv[2:]
        if args[:1] == ["--board"]:
            return record_all(args[2:], args[1])
        return record_all(args)
    if sys.argv[1:2] == ["matrix"]:
        return show_matrix()
    problems = check(DRIVERS, VERINO)
    for p in problems:
        print("FAIL", p)
    print("driver evidence:", "FAIL" if problems else "ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
