# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Runs every simulation scenario of Verino's examples and of Simora's own spikes, each with its failing twin.

For each examples/<name>/sim/<scenario>.yaml (Verino) or spikes/<name>/sim/<scenario>.yaml (Simora) with a <scenario>-fail.yaml next to it: build the firmware the
scenario names (pio run -e <env> in the example), run the scenario (must pass) and the twin (must fail at
the step its first comment line names: "... at step N"). Engines are taken from the board; scenarios for an
engine that is not set up (RENODE, QEMU_XTENSA, ESP_EMU) are skipped and listed.

    VERINO_DIR=../verino RENODE=... QEMU_XTENSA=... python3 checks/verino_examples.py [--slim] [name ...]
Spikes build against VERINO_DIR and VERINO_DRIVERS_DIR (default: ../verino-drivers). --slim keeps only the
flash images and ELF of each ESP-IDF build once its example is done (a full run fills a small disk otherwise).
"""
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.margins import narrow  # noqa: E402

slim = False
spent = {"build": 0.0}   # seconds with the build lock held: the time in which no other build could go on
ENV_OF = {"renode": "RENODE", "qemu": "QEMU_XTENSA", "esp-emu": "ESP_EMU"}


def run(scenario: Path, out: Path) -> dict:
    (out / "report.json").unlink(missing_ok=True)   # a run that crashes must not pass with the report of an earlier one
    subprocess.run([sys.executable, "-m", "simora", "run", str(scenario), "--out", str(out)], cwd=ROOT,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not (out / "report.json").exists():
        return {"result": "no report (the runner crashed)"}
    return json.loads((out / "report.json").read_text())


def build(cmd: list, cwd: Path, lock: Path) -> bool:
    """One build at a time across processes: two first builds would install the same PlatformIO packages into each
    other (scripts/scenarios.sh JOBS=3 on a new machine). A build uses every core anyway; the runs stay parallel."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        t0 = time.monotonic()
        for link in cwd.glob(".pio/libdeps/*/*.pio-link"):   # to a folder that is gone (another VERINO_DIR before): PlatformIO crashes on it
            uri = json.loads(link.read_text())["spec"]["uri"]
            if uri.startswith("symlink://") and not Path(uri.removeprefix("symlink://")).exists():
                link.unlink()
        done = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL).returncode == 0
        spent["build"] += time.monotonic() - t0
        return done


def main(names) -> int:
    verino = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino")).resolve()
    os.environ.setdefault("VERINO_DIR", str(verino))
    os.environ.setdefault("VERINO_DRIVERS_DIR", str((ROOT.parent / "verino-drivers").resolve()))
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "simora-verino-check"
    failures, skipped, built = [], [], {}
    for sim in sorted(verino.glob("examples/*/sim")) + sorted(ROOT.glob("spikes/*/sim")):
        ex = sim.parent
        if names and ex.name not in names:
            continue
        for twin in sorted(sim.glob("*-fail.yaml")):
            scen = twin.with_name(twin.name.replace("-fail.yaml", ".yaml"))
            if not scen.exists():   # a strict twin whose passing side is the lenient run (i2c-bmp280 early read)
                scen = twin.with_name(twin.name.replace("-fail.yaml", "-lenient.yaml"))
            stem = twin.name[:-len("-fail.yaml")]
            while not scen.exists() and "-" in stem[len("scenario-"):]:   # a second twin of a scenario:
                stem = stem.rsplit("-", 1)[0]                              # scenario-blackpill-ili9341-shift-fail
                scen = twin.with_name(stem + ".yaml")
            if not scen.exists():
                print(f"FAIL {ex.name}/{twin.stem}: no scenario beside this twin")
                failures.append(f"{ex.name}/{twin.stem}")
                continue
            sc = yaml.safe_load(scen.read_text())
            bd = sc["board"] if isinstance(sc["board"], dict) else yaml.safe_load((sim / sc["board"]).read_text())
            engine = bd["engine"]
            var = "QEMU_RISCV32" if bd.get("machine") == "esp32c3" and engine == "qemu" else ENV_OF[engine]   # the RISC-V chips: qemu-system-riscv32
            label = f"{ex.name}/{scen.stem}"
            if not os.environ.get(var):
                skipped.append(f"{label} ({var} not set)")
                continue
            # the firmware, the twin's (often an env of its own), and images either of them serves (services.http routes with file: .pio/build/<env>/...)
            both = [sc, yaml.safe_load(twin.read_text())]
            files = [x["firmware"] for x in both] + [r["file"] for x in both for r in x.get("services", {}).get("http", {}).get("routes", [])
                                                     if "/.pio/build/" in "/" + r.get("file", "")]
            unbuilt, spent["build"] = [], 0.0
            for f in files:
                env = Path(f).parts[-2]
                if (ex, env) not in built:
                    ini = (ex / "platformio.ini").read_text() if (ex / "platformio.ini").exists() else ""
                    # the scenario's own "Build first: python -m simora build ..." line wins (a --base build is a
                    # few MB; pio run of an ESP-IDF env is ~150 MB), then pio run of the env, then an existing file
                    cmd = next((m.group(1) for p in (scen, twin) for line in p.read_text().splitlines()[:5]
                                if line.startswith("#") and (m := re.search(r"Build first:\s*python -m simora (build .+)$", line))
                                and Path(m.group(1).split("--out", 1)[-1].strip().split()[0]).name == env), None)
                    if cmd:
                        built[ex, env] = build([sys.executable, "-m", "simora", *cmd.split()], ROOT, tmp / "build.lock")
                    elif f"[env:{env}]" in ini:
                        built[ex, env] = build(["pio", "run", "-s", "-e", env], ex, tmp / "build.lock")
                    elif (ex / "build.sh").exists():
                        built[ex, env] = build(["bash", "build.sh", env], ex, tmp / "build.lock")
                    else:   # no env of platformio.ini: the file has to be there already
                        built[ex, env] = (sim / f).resolve().exists()
                if not built[ex, env]:
                    unbuilt.append(env)
            if unbuilt:
                print(f"FAIL {label}: no firmware from {', '.join(dict.fromkeys(unbuilt))}")
                failures.append(label)
                continue
            m = re.search(r"at step (\d+)", twin.read_text().splitlines()[0])
            step = int(m.group(1)) if m else None   # a twin without the note only has to fail
            t0 = time.monotonic()
            good, bad = run(scen, tmp / label), run(twin, tmp / f"{label}-fail")
            print(f"time {label}: {engine} build {spent['build']:.1f} run {time.monotonic() - t0:.1f}")
            bad_step = next((s["n"] for s in bad.get("steps", []) if s["result"] == "fail"), None)
            ok = good["result"] == "pass" and bad["result"] == "fail" and (step is None or bad_step == step)
            # --late does not judge shares of the run: a twin that is wrong only in its share has nothing to fail at
            ok = ok or bool(os.environ.get("SIMORA_LATE")) and good["result"] == bad["result"] == "pass" and not {"power_time", "battery"}.isdisjoint(both[1])
            print(f"{'ok  ' if ok else 'FAIL'} {label}: scenario {good['result']}, twin {bad['result']}"
                  f" at step {bad_step} (expected {step if step is not None else "any"})")
            for which, r in (("scenario", good), ("twin", bad)):
                if r["result"] == "error":   # one line, Simora's own words: scenarios.sh and the CI job show it
                    print(f"error {label}: {which}: {' '.join(str(r.get('error')).split())[:300]}")
            if good["result"] == "pass" and ROOT in scen.parents:
                for x in narrow(sc["steps"], good["steps"]):
                    print(f"narrow {label}: step {x['n']}: {1000 * x['took_s']:.4g} of {1000 * x['window_s']:.4g} ms: {x['step'][:80]}")
            if note := good.get("clock", {}).get("note"):   # the scenario's clock is not the one the firmware set
                print(f"note {label}: {note}")
            if good["result"] == "fail" and "sim" in scen.parts and ROOT in scen.parents:   # Simora's own scenario: what the step saw (Verino's stay out of public logs)
                st = next((s for s in good["steps"] if s["result"] == "fail"), None)
                print(f"error {label}: every step passed; " + "; ".join(str(v) for k, v in good.items() if k.endswith("_wrong"))[:300] if st is None else
                      f"error {label}: step {st['n']} {st['step']}: {' '.join(str(st.get('hint') or st.get('seen')).split())[:300]}")
            elif good["result"] == "fail":   # Verino's: the step's number and the numbers it saw, no text
                st = next((s for s in good["steps"] if s["result"] == "fail"), {})
                seen = str(st.get("seen") or st.get("hint") or "")
                print(f"error {label}: step {st.get('n')}, numbers seen: {' '.join(re.findall(r'-?[0-9]+[.]?[0-9]*', seen)[:12]) or 'none'}; "
                      f"at {good.get('time_virtual_s')} s of the device, {good.get('time_wall_s')} s of the computer")
            if not ok:
                failures.append(label)
        if slim:   # the example is done: keep each ESP-IDF build's flash images and ELF, drop the rest
            for d in (ex / ".pio" / "build").glob("esp*"):
                for x in d.iterdir():
                    if not (x.suffix == ".bin" or x.name == "firmware.elf"):
                        shutil.rmtree(x) if x.is_dir() else x.unlink()
    for s in skipped:
        print(f"skip {s}")
    print("example scenarios:", "PASS" if not failures else f"FAIL {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    slim = "--slim" in args   # ESP-IDF builds take 150-500 MB each; --slim drops them after each example
    sys.exit(main([a for a in args if a != "--slim"]))
