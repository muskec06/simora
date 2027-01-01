# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The bytes a leaking app loses an hour against the formula: python checks/heap_loss.py [env ...] (spikes/heap, phase 29/02).

Every fifth request keeps its buffer of 96 bytes. The formula: what the allocator takes for 96 bytes, times the requests an hour the app itself reports, by five.
newlib-nano takes the size rounded up to 4 and 8 bytes more, ESP-IDF's TLSF 4 more. The two agree within one buffer in each fifth of the run.
Builds with PlatformIO (. scripts/env.sh first), --built: the builds are there already."""
import argparse, json, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKE = ROOT / "spikes" / "heap"
BYTES, FORGET, REQUESTS = 96, 5, 300
ENVS = ("blackpill", "nucleo_g071rb", "nrf52840_dk", "mimxrt1064_evk", "esp32c3", "esp32")


def one(env: str) -> str:
    """"" or what is wrong."""
    text = (SPIKE / "sim" / f"scenario-{env}-fail.yaml").read_text()
    for old, new in ((r"REQUEST 100', within: \w+", f"REQUEST {REQUESTS}', within: 33s"), (r"timeout: \w+", "timeout: 40s"), (r"firmware: \.\.", f"firmware: {SPIKE}")):
        text, n = re.subn(old, new, text)
        if n != 1:
            return f"its scenario holds {old!r} {n} times, not once"
    with tempfile.TemporaryDirectory(prefix="simora-heap-") as tmp:
        (Path(tmp) / "long.yaml").write_text(text)
        subprocess.run([sys.executable, "-m", "simora", "run", f"{tmp}/long.yaml", "--out", tmp], cwd=ROOT, capture_output=True)
        r = json.loads((Path(tmp) / "report.json").read_text())
    if any(s["result"] != "pass" for s in r.get("steps") or [{"result": "none"}]) or "heap" not in r:
        return r.get("error") or r.get("heap_wrong") or "the run did not reach its end"
    began, ended = (s["at_s"] for s in r["steps"])
    block = (BYTES + 3) // 4 * 4 + (4 if env.startswith("esp32") else 8)
    want, got = block * REQUESTS / FORGET / (ended - began) * 3600, r["heap"]["lost_per_hour"]
    slack = block / (r["heap"]["over_s"] / 5) * 3600
    print(f"{env}: {got} bytes an hour, {want:.0f} by the formula ({got / want - 1:+.1%})", flush=True)
    return "" if abs(got - want) <= slack else f"{got} bytes an hour, the formula says {want:.0f}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("envs", nargs="*", default=ENVS)
    ap.add_argument("--built", action="store_true")
    a = ap.parse_args()
    if not a.built:
        subprocess.run(["pio", "run", "-s", *(x for e in a.envs for x in ("-e", f"{e}_leak"))], cwd=SPIKE, check=True)
    with ThreadPoolExecutor(3) as pool:
        bad = {e: why for e, why in zip(a.envs, pool.map(one, a.envs)) if why}
    for e, why in bad.items():
        print(f"FAIL {e}: {why}")
    print(f"heap loss: {len(a.envs)} boards, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
