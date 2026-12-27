# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The functions that a run reports as run or not are those that the source says: python checks/coverage_list.py [boards] [--built] (phase 30/01).

spikes/coverage/src/app.cpp and logic.cpp mark each function with `runs: always | button | never | nobody`. For every board the run with the button and its twin without
are compared with the marks, function by function, and the two added up must miss `never` alone."""
import argparse, json, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.coverage import together  # noqa: E402

SPIKE = ROOT / "spikes" / "coverage"
ENVS = ("blackpill", "nucleo_g071rb", "nrf52840_dk", "mimxrt1064_evk", "esp32", "esp32c3", "esp32s3")
MADE = {"main", "app_main", "limited"}   # by VR_APP; and one that the compiler may put into its caller


def marks() -> dict:
    """{function as the report names it: mark}, from the source."""
    out = {}
    for line in "\n".join((SPIKE / "src" / f).read_text() for f in ("app.cpp", "logic.cpp")).splitlines():
        if m := re.search(r"// runs: (\w+)\s*(\S*)$", line):
            name = re.search(r"(\w+)\(", re.sub(r"\[\[.*?\]\]|APART", "", line))[1]
            out[m[2] or name] = m[1]
    return out


def one(env: str) -> str:
    """"" or what is wrong."""
    want, reports, wrong = marks(), [], []
    for twin in ("", "-fail"):
        with tempfile.TemporaryDirectory(prefix="simora-coverage-") as tmp:
            subprocess.run([sys.executable, "-m", "simora", "run", str(SPIKE / "sim" / f"scenario-{env}{twin}.yaml"), "--out", tmp], cwd=ROOT, capture_output=True)
            r = json.loads((Path(tmp) / "report.json").read_text())
        if "coverage" not in r or any(s["result"] == "fail" for s in r["steps"]):
            return r.get("error") or "a step failed"
        reports.append(r)
        got = {k: {n.split(": ")[1] for n in r["coverage"][k]} - MADE for k in ("ran", "never", "not_linked")}
        ran = {"always"} if twin else {"always", "button"}
        for k, fits in (("ran", ran), ("never", {"never", "button"} - ran), ("not_linked", {"nobody"})):
            if got[k] != (should := {n for n, mark in want.items() if mark in fits}):
                wrong.append(f"{'twin' if twin else 'run'}, {k}: {sorted(got[k] ^ should)}")
    both = {n.split(": ")[1] for n in together(reports)["never"]}
    if both != {n for n, mark in want.items() if mark == "never"}:
        wrong.append(f"together, never: {sorted(both)}")
    print(f"{env}: {len(want)} functions, {'as the source says' if not wrong else 'DIFFERENT'}; with the button {reports[0]['coverage']['percent']} %, without {reports[1]['coverage']['percent']} %", flush=True)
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
    print(f"coverage list: {len(a.envs)} boards, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
