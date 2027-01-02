# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora init` on projects without Verino, each copied to a folder of its own: python checks/init_projects.py [--spikes own,own-stm32] [--envs a,b] [--jobs 3]
Per environment that is built (or with --build): init must write both files, the scenario must pass and its twin fail, without an edit. The spike's own first line is
not told to it. Afterwards `simora init` again must leave both files as they are."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKES = ("own", "own-stm32", "own-idf", "own-arduino", "own-zephyr", "nuvoton", "samd21")
ELF_ONLY = {"nuvoton": {"UART_TxRxFunction": "NuMaker-M032SE", "SYS_PLLClockOutput": "M032SE3AE"}}   # no project file: the ELF alone, and --board (built by the spike's build.sh)


INSTALL = threading.Lock()   # two PlatformIO builds must not install the same toolchain at the same time


def why(text: str) -> str:
    """The line that names the error, else the last one that is more than a ruler."""
    lines = [line for line in text.strip().splitlines() if re.search(r"[A-Za-z0-9]", line) and not line.endswith("the end of its output:")]
    return next((line for line in lines if re.search(r"error", line, re.I)), lines[-1] if lines else "no output")[:200]


def elf_only(spike: Path, name: str, chip: str) -> tuple:
    subprocess.run(["bash", "build.sh", name], cwd=spike, check=True)
    with tempfile.TemporaryDirectory(prefix="simora-init-") as t:
        elf = Path(t) / "their app.elf"
        shutil.copy2(spike / "out" / name / "firmware.elf", elf)
        r = subprocess.run([sys.executable, "-m", "simora", "init", str(elf), "--board", chip], capture_output=True, text=True, cwd=ROOT)
        said = [line for line in r.stdout.splitlines() if line.startswith("at ")] or [why(r.stderr or r.stdout)]
        return spike.name, name, r.returncode == 0, said[0]


def one(spike: Path, env: str) -> tuple:
    if spike.name in ELF_ONLY:
        return elf_only(spike, env, ELF_ONLY[spike.name][env])
    with tempfile.TemporaryDirectory(prefix="simora-init-") as t:
        # a space in the path, as people have; ESP-IDF itself refuses to build in such a folder
        copy = Path(t) / ("their-project" if env.startswith("idf") or spike.name == "own-idf" else "their project")
        copy.mkdir()
        for f in spike.iterdir():
            if f.name not in ("sim", ".pio", "gen.py"):
                (shutil.copytree if f.is_dir() else shutil.copy2)(f, copy / f.name)
        if (spike / ".pio" / "build" / env).exists():
            shutil.copytree(spike / ".pio" / "build" / env, copy / ".pio" / "build" / env, ignore=shutil.ignore_patterns("*.o", "*.a", "lib*", "esp-idf"))
            (copy / ".pio" / "build" / env / "firmware.elf").touch()
        if not (copy / ".pio").exists():
            with INSTALL:
                subprocess.run(["pio", "pkg", "install", "-s", "-d", str(copy), "-e", env], capture_output=True)
        cmd = [sys.executable, "-m", "simora", "init", str(copy), "-e", env]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
        said = [line for line in r.stdout.splitlines() if line.startswith("at ")] or [why(r.stderr or r.stdout)]
        files = [copy / "sim" / f"scenario-{env}{twin}.yaml" for twin in ("", "-fail")]
        if r.returncode or not all(f.exists() for f in files):
            return spike.name, env, False, said[0] if said else f"exit {r.returncode}"
        was = [f.read_bytes() for f in files]
        again = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
        reports = [json.loads((copy / "sim" / ".simora" / f.stem / "report.json").read_text())["result"] for f in files]
        ok = reports == ["pass", "fail"] and again.returncode == 2 and "is there already" in again.stderr and was == [f.read_bytes() for f in files]
        return spike.name, env, ok, said[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spikes", default=",".join(SPIKES))
    ap.add_argument("--envs", default="")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--build", action="store_true", help="environments that are not built yet, too")
    a = ap.parse_args()
    jobs = []
    for name in a.spikes.split(","):
        spike = ROOT / "spikes" / name
        if name in ELF_ONLY:
            jobs += [(spike, e) for e in ELF_ONLY[name] if not a.envs or e in a.envs.split(",")]
            continue
        envs = [line.strip()[5:-1] for line in (spike / "platformio.ini").read_text().splitlines() if line.startswith("[env:")]
        jobs += [(spike, e) for e in envs if (not a.envs or e in a.envs.split(",")) and (a.build or (spike / ".pio" / "build" / e / "firmware.elf").exists())]
    first = {spike: i for i, (spike, _) in reversed(list(enumerate(jobs)))}.values() if a.build else ()
    results = {i: one(*jobs[i]) for i in first}   # alone: on a new computer two first builds break each other's PlatformIO folder and ESP-IDF's Python environment
    with ThreadPoolExecutor(a.jobs) as pool:
        results.update(pool.map(lambda i: (i, one(*jobs[i])), [i for i in range(len(jobs)) if i not in results]))
    results = [results[i] for i in range(len(jobs))]
    for spike, env, ok, said in results:
        print(f"{'ok  ' if ok else 'FAIL'} {spike:12} {env:28} {said}")
    print(f"init: {sum(r[2] for r in results)} of {len(results)} projects start without an edit")
    return 0 if results and all(r[2] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
