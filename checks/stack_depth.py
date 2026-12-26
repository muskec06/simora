# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The depth of a stack against the compiler's own numbers: python checks/stack_depth.py [env ...] (spikes/stacks, phase 29/01).

The app calls itself 24 frames deep in one task and 4 in another, both otherwise the same: their stacks must differ by 20 frames, whose size the
compiler wrote with -fstack-usage, within one frame (bytes at its end that only an interrupt writes; exact on Cortex-M). main's own stack without tasks must be at least 24 frames deep and at most FEW_BYTES more (its callers).
Builds with PlatformIO (. scripts/env.sh first), --built: the builds are there already."""
import argparse, json, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKE = ROOT / "spikes" / "stacks"
DEEP, SHALLOW, FEW_BYTES = 24, 4, 512
ENVS = ("blackpill", "blackpill_bare", "nucleo_g071rb", "nrf52840_dk", "mimxrt1064_evk", "esp32c3", "esp32")


def frame(env: str) -> int:
    found = {int(m[1]) for p in (SPIKE / ".pio/build" / env).rglob("app*.su") if (m := re.search(r"dig\(int\)\t(\d+)\tstatic", p.read_text()))}
    if len(found) != 1:
        raise SystemExit(f"{env}: no stack usage of dig() from the compiler: {found}")
    return found.pop()


def one(env: str) -> str:
    """"" or what is wrong."""
    with tempfile.TemporaryDirectory(prefix="simora-stacks-") as tmp:
        subprocess.run([sys.executable, "-m", "simora", "run", str(SPIKE / "sim" / f"scenario-{env}.yaml"), "--out", tmp], cwd=ROOT, capture_output=True)
        r = json.loads((Path(tmp) / "report.json").read_text())
    if r["result"] != "pass":
        return r.get("error") or r.get("stack_wrong") or "the scenario failed"
    used, size = {s["stack"]: s.get("used", -s["left"]) for s in r["stacks"]}, frame(env)   # without a known size: the difference of what is left, equal stacks
    got, want = (used["main"], DEEP * size) if "bare" in env else (used["deep"] - used["shallow"], (DEEP - SHALLOW) * size)
    print(f"{env}: {got} bytes, {want} by the compiler ({size} a frame); " + ", ".join(f"{s['stack']} {s['left']}" for s in r["stacks"]), flush=True)
    fits = want <= got <= want + FEW_BYTES if "bare" in env else abs(got - want) < size
    return "" if fits else f"{got} bytes, the compiler says {want}"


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
    print(f"stack depth: {len(a.envs)} boards, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
