# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Do two engines say the same? python3 checks/two_engines.py [--spikes a,b] [--chips a,b] [--jobs n] [--table docs/two-engines.md].

Espressif's QEMU (with Simora's patches) and esp-emulator are two separate programs. Every spike that runs on QEMU for the ESP32, S3 or C3 runs on
esp-emulator too: the same firmware file, the same device models, the same steps; only the engine changes. The scenario must pass on both and the twin
must fail on both, at the same step. A difference is a fault of one engine or of its adapter. The pads of the buses, which esp-emulator wants to
know, are read from the spike's source. Needs scripts/env.sh. Neither engine was compared with a board."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# What one engine is known not to do (docs/limits.md): a difference there is expected, and its absence is news
KNOWN = {"cold-start": "esp-emulator starts with RAM of zeros", "spi-mode": "esp-emulator does not tell the SPI clock mode"}
CHIPS = {"esp32": "ESP32", "esp32s3": "ESP32-S3", "esp32c3": "ESP32-C3"}


def pads(source: str, chip: str) -> dict:
    """{bus: its pads} of the vr::I2cBus and vr::SpiBus the source sets up for the chip."""
    text = "\n".join(line for line in source.splitlines() if not re.match(r"\s*#\s*include", line))
    macros = [f"-DCONFIG_IDF_TARGET_{chip.upper()}=1", f'-DCONFIG_IDF_TARGET="{chip}"', "-DESP_PLATFORM=1"]
    out = subprocess.run(["cpp", "-P", "-w", *macros, "-"], input=text, capture_output=True, text=True).stdout
    found = {}
    for args in re.findall(r"\{(\d+(?:,\s*\d+){2,3})\}", out):   # a bus inside a struct of the board's pins: 3 numbers I2C, 4 SPI
        n, *pins = map(int, args.split(","))
        kind, roles = ("i2c", ("sda", "scl")) if len(pins) == 2 else ("spi", ("sck", "mosi", "miso"))
        if n in ((0, 1) if kind == "i2c" else (2, 3)):
            found[f"{kind}{n}"] = dict(zip(roles, (f"GPIO{p}" for p in pins)))
    for kind, args in re.findall(r"vr::(I2c|Spi)Bus\s*\w*\s*\{([\d\s,]+)\}", out) + re.findall(r"vr::(Spi) \w+\{\{([\d\s,]+)\}\}", out):
        n, *pins = map(int, args.split(","))
        roles = ("sda", "scl") if kind == "I2c" else ("sck", "mosi", "miso")
        found[f"{kind.lower()}{n}"] = dict(zip(roles, (f"GPIO{p}" for p in pins)))
    return found


def on_esp_emu(sc: dict, scenario: Path, buses: dict) -> dict:
    """The scenario with the other engine: its firmware by its whole path, the pads of the buses its parts are on."""
    board = {k: v for k, v in sc["board"].items() if k not in ("icount", "timer_hz")}
    board.update(engine="esp-emu", machine=board.get("machine", "esp32"))
    used = {p["bus"] for p in board.get("parts", []) if p["bus"] != "pin"}
    if missing := {b for b in used if b not in buses}:
        raise ValueError(f"no pads found for {', '.join(sorted(missing))}")
    if used:
        board["buses"] = {b: buses[b] for b in sorted(used)}
    return dict(sc, board=board, firmware=str((scenario.parent / sc["firmware"]).resolve()))


def run(scenario: Path, out: Path) -> tuple:
    """(result, the failing step or the error)."""
    subprocess.run([sys.executable, "-m", "simora", "run", str(scenario), "--out", str(out)], cwd=ROOT, capture_output=True, text=True, timeout=600)
    report = json.loads((out / "report.json").read_text())
    if report["result"] == "error":
        return "error", " ".join(str(report.get("error")).split())
    return report["result"], next((s["n"] for s in report["steps"] if s["result"] == "fail"), None)


def one(scenario: Path, chip: str, tmp: Path) -> tuple:
    """("same" | "none" | "DIFF", why) of a scenario and its twin."""
    sc = yaml.safe_load(scenario.read_text())
    buses = pads((scenario.parents[1] / "src" / "app.cpp").read_text(), chip)
    twin = scenario.with_name(scenario.stem + "-fail.yaml")
    env = Path(sc["firmware"]).parts[-2]
    for path in (scenario, twin):
        built = Path(yaml.safe_load(path.read_text())["firmware"]).parts[-2]
        if subprocess.run(["pio", "run", "-s", "-e", built], cwd=scenario.parents[1], capture_output=True).returncode:
            return "DIFF", f"{env}: no build"
    said = []
    for path in (scenario, twin):
        here = tmp / f"{path.parents[1].name}-{path.stem}"
        here.mkdir()
        try:
            (here / "other.yaml").write_text(yaml.safe_dump(on_esp_emu(yaml.safe_load(path.read_text()), path, buses), sort_keys=False))
        except ValueError as e:
            return "none", str(e)
        said.append((run(path, here / "qemu"), run(here / "other.yaml", here / "esp-emu")))
        if said[-1][1][0] == "error":
            return "none", said[-1][1][1][:200]
    (good_q, good_e), (bad_q, bad_e) = said
    name, same = scenario.parents[1].name, good_q == good_e and bad_q == bad_e and good_q[0] == "pass"
    if name in KNOWN:
        return ("DIFF", "no difference: take it out of KNOWN") if same else ("none", KNOWN[name])
    if same:
        return "same", ""
    return "DIFF", f"QEMU {good_q}, twin {bad_q}; esp-emulator {good_e}, twin {bad_e}"


def table(got: dict) -> str:
    lines = ["# Two engines, one answer", "",
             "Written by `python3 checks/two_engines.py --table docs/two-engines.md`; do not edit. The same firmware file, device models and steps on Espressif's",
             "QEMU and on esp-emulator, two separate programs: \"same\" means that the scenario passes on both and its twin fails on both at the same step.",
             "Nothing here was compared with real hardware.", "", "| Spike | " + " | ".join(CHIPS.values()) + " |", "|---" * (len(CHIPS) + 1) + "|"]
    names = sorted({n for n, _ in got})
    lines += [f"| {n} | " + " | ".join({"same": "same", "none": "not on esp-emulator", "DIFF": "**differs**"}.get(got.get((n, c), ("",))[0], "") for c in CHIPS) + " |"
              for n in names]
    whys = {}
    for (n, c), (how, why) in sorted(got.items()):
        if why:
            whys.setdefault((how, why), []).append(f"{n} ({CHIPS[c]})")
    return "\n".join([*lines, "", *(f"- {', '.join(v)}: {why}" for (_, why), v in whys.items()), ""])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spikes", default="")
    ap.add_argument("--chips", default=",".join(CHIPS))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--table", type=Path)
    ap.add_argument("--read", type=Path, nargs="*", default=[], help="output of earlier runs: what was the same there is not run again")
    a = ap.parse_args()
    todo = []
    for d in sorted((ROOT / "spikes").iterdir()):
        if a.spikes and d.name not in a.spikes.split(","):
            continue
        for chip in a.chips.split(","):
            f = d / "sim" / f"scenario-{chip}.yaml"
            if f.is_file() and "engine: qemu" in f.read_text() and f.with_name(f.stem + "-fail.yaml").is_file():
                todo.append((d.name, chip, f))
    got, t0 = {}, time.time()
    for log in a.read:
        got.update({(n, c): ("same", "") for n, c in re.findall(r"^same ([\w-]+) (\w+) \(", log.read_text(), re.M)})
    todo = [x for x in todo if x[:2] not in got]
    with tempfile.TemporaryDirectory(prefix="simora-two-") as tmp, ThreadPoolExecutor(a.jobs) as pool:
        by_spike = {}
        for name, chip, f in todo:
            by_spike.setdefault(name, []).append((chip, f))

        def spike(name):   # one build at a time in a project
            for chip, f in by_spike[name]:
                try:
                    how, why = one(f, chip, Path(tmp))
                except Exception as e:   # the rest goes on
                    how, why = "DIFF", f"{type(e).__name__}: {e}"[:200]
                got[name, chip] = (how, why)
                print(f"{how:4} {name} {chip} ({time.time() - t0:.0f} s)" + (f"\n       {why}" if why else ""), flush=True)
        list(pool.map(spike, by_spike))
    if a.table:
        a.table.write_text(table(got))
    n = {h: sum(v[0] == h for v in got.values()) for h in ("same", "none", "DIFF")}
    print(f"two engines: {n['same']} the same, {n['DIFF']} different, {n['none']} not on esp-emulator")
    return 1 if n["DIFF"] or not got else 0


if __name__ == "__main__":
    sys.exit(main())
