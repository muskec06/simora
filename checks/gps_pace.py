# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Bytes a service sends reach the firmware's UART on virtual time, on Renode's STM32 boards (phase 4 / 03).

Verino's `buses` example logs the GPS service's fix of every second. Here each fix must be printed within 300 ms
of the second it belongs to; a stream that is received too slowly falls further behind with every fix. The twin
gives the UARTs Renode's default clock (`uart_hz: 8000000`, about 767 baud for 9600) and must fail.

    python3 checks/gps_pace.py [board ...]      # default: f411 f401 f446 blackpill; about 20 s a board

Needs RENODE, VERINO_DIR and the example's built firmware (scripts/scenarios.sh buses). It does not build.
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SIM = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino")).resolve() / "examples" / "buses" / "sim"
FIXES, LATE_MS = 4, 300


def run(job: tuple) -> tuple:
    name, twin, out = job
    src = SIM / f"scenario-{name}.yaml"
    sc = yaml.safe_load(src.read_text())
    fw = (SIM / sc["firmware"]).resolve()
    if not fw.is_file():
        return name, twin, "error", f"build it first: {fw}"
    if twin:
        sc["board"]["uart_hz"] = 8000000
    sc["firmware"] = str(fw)
    sc["timeout"] = f"{FIXES + 2}s"
    sc["steps"] = [{"expect": {"uart": rf"\$GPGGA,{n:06d}\.00", "within": f"{1000 * n + LATE_MS}ms" if n == 1 else
                               f"{1000 + LATE_MS}ms", "new": n > 1}} for n in range(1, FIXES + 1)]
    f = out / f"{name}{'-fail' if twin else ''}.yaml"
    f.write_text(yaml.safe_dump(sc))
    subprocess.run([sys.executable, "-m", "simora", "run", str(f), "--out", str(out / f.stem)], cwd=ROOT,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = json.loads((out / f.stem / "report.json").read_text())
    bad = next((s["step"] for s in r.get("steps", []) if s["result"] == "fail"), r.get("error", ""))
    return name, twin, r["result"], bad


def main() -> int:
    names = sys.argv[1:] or ["f411", "f401", "f446", "blackpill"]
    out = Path(tempfile.mkdtemp(prefix="simora-gps-"))
    failed = 0
    with ThreadPoolExecutor(2) as pool:
        for name, twin, got, detail in pool.map(run, [(n, t, out) for n in names for t in (False, True)]):
            ok = got == ("fail" if twin else "pass")
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}{' twin' if twin else ''}: {got} {detail}", flush=True)
    print("gps pace:", "FAIL" if failed else "ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
