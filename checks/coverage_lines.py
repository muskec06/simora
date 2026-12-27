# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The lines that a run reports as run or not are gcov's: python checks/coverage_lines.py [envs] [--built] (phase 30/02).

spikes/coverage/src/logic.cpp needs no chip. The firmware calls it with 0 and 5, and with 300 when the button is pressed; here the computer's compiler builds
the same file with --coverage and calls it with the same numbers. For every line that both know:
  _o0 builds      (-O0 for the app's files) run or never is gcov's for every line; only the labels of a switch may be missing, which have no code
  release builds  the optimiser moves and merges code: at most WRONG lines may differ, and the check prints how many are not known"""
import argparse, json, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKE = ROOT / "spikes" / "coverage"
ENVS = ("blackpill", "blackpill_o0", "nucleo_g071rb", "nrf52840_dk", "mimxrt1064_evk", "esp32", "esp32c3", "esp32c3_o0")
CALLS = {"": (0, 5, 300), "-fail": (0, 5)}   # the scenario presses the button, its twin does not
WRONG = 3
LABELS = 4


def gcov(calls: tuple) -> dict:
    """{line: did it run} of logic.cpp on the computer."""
    with tempfile.TemporaryDirectory(prefix="simora-gcov-") as tmp:
        (Path(tmp) / "main.cpp").write_text('#include "logic.h"\nvolatile int sink;\nint main() { ' + " ".join(f"sink = logic({c});" for c in calls) + " return 0; }\n")
        subprocess.run(["g++", "-O0", "--coverage", f"-I{SPIKE / 'src'}", "main.cpp", str(SPIKE / "src/logic.cpp"), "-o", "logic"], cwd=tmp, check=True)
        subprocess.run(["./logic"], cwd=tmp, check=True)
        text = subprocess.run(["gcov", "--json-format", "-t", "logic-logic.gcda"], cwd=tmp, check=True, capture_output=True, text=True).stdout
    out = {}
    for f in json.loads(text)["files"]:
        if f["file"].endswith("logic.cpp"):
            for line in f["lines"]:
                out[line["line_number"]] = out.get(line["line_number"], False) or line["count"] > 0
    return out


def one(env: str) -> str:
    """"" or what is wrong."""
    wrong, said = [], []
    for twin, calls in CALLS.items():
        want = gcov(calls)
        with tempfile.TemporaryDirectory(prefix="simora-lines-") as tmp:
            text = (SPIKE / "sim" / f"scenario-{env.removesuffix('_o0')}{twin}.yaml").read_text()
            (Path(tmp) / "s.yaml").write_text(text.replace("firmware: ../.pio/build/" + env.removesuffix("_o0"), f"firmware: {SPIKE}/.pio/build/{env}"))
            subprocess.run([sys.executable, "-m", "simora", "run", f"{tmp}/s.yaml", "--out", tmp], cwd=ROOT, capture_output=True)
            r = json.loads((Path(tmp) / "report.json").read_text())
        lines = r.get("coverage", {}).get("lines", {}).get("src/logic.cpp")
        if not lines or any(s["result"] == "fail" for s in r["steps"]):
            return r.get("error") or "a step failed, or the firmware has no line numbers"
        differ = [n for n, ran in want.items() if n in lines["never" if ran else "ran"]]
        silent = [n for n in want if n not in lines["ran"] + lines["never"]]
        if len(differ) > (0 if env.endswith("_o0") else WRONG):
            wrong.append(f"{'twin' if twin else 'run'}: not as gcov: {differ}")
        if env.endswith("_o0") and (len(silent) > LABELS or not r["coverage"]["lines_exact"]):
            wrong.append(f"{'twin' if twin else 'run'}: {len(silent)} lines not known: {silent}")
        never = [n for n, ran in want.items() if not ran]
        said.append(f"{len(want) - len(silent) - len(differ)} of {len(want)} lines as gcov, {len(differ)} not, {len(silent)} not known, {len(set(never) & set(lines['never']))} of {len(never)} that never ran found")
    print(f"{env}: with the button {said[0]}; without {said[1]}", flush=True)
    return "; ".join(wrong)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("envs", nargs="*", default=ENVS)
    ap.add_argument("--built", action="store_true")
    a = ap.parse_args()
    if not a.built:
        subprocess.run(["pio", "run", "-s", *(x for e in a.envs for x in ("-e", e))], cwd=SPIKE, check=True)
    with ThreadPoolExecutor(3) as pool:
        bad = {e: why for e, why in zip(a.envs, pool.map(one, a.envs)) if why}
    for e, why in bad.items():
        print(f"FAIL {e}: {why}")
    print(f"coverage lines: {len(a.envs)} builds, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
