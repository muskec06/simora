# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PlatformIO's target `simulate` (phase 33/02): `pio run -t simulate` builds the environment, then runs its scenarios in sim/ and their twins. Loaded by the
project's sim/simora_pio.py, which `simora init` writes. A scenario belongs to the environment whose build folder its `firmware:` names."""
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENGINES = ("RENODE", "QEMU_XTENSA", "QEMU_RISCV32", "ESP_EMU")


def scenarios(sim: Path, name: str) -> list:
    """The files of the environment `name`; one whose firmware is not in a PlatformIO build folder belongs to every environment."""
    found = []
    for f in sorted(sim.glob("scenario*.yaml")):
        m = re.search(r"(?m)^firmware:\s*['\"]?.*?\.pio/build/([^/]+)/", f.read_text(encoding="utf-8", errors="replace"))
        if not m or m.group(1) == name:
            found.append(f)
    return found


def verdict(f: Path, code: int) -> tuple:
    """(as it must be, in words). `simora run`: 0 pass, 1 fail, 2 it could not run; a twin that could not run has shown nothing."""
    twin = f.stem.endswith("-fail")
    if code not in (0, 1):
        return False, "could not run"
    return (code == 1) == twin, ("fail" if code else "pass") + (", as it must" if twin and code else ", but it must fail" if twin else "")


def simulate(project: Path, name: str, home: dict, say=print) -> int:
    files = scenarios(project / "sim", name)
    if not files:
        say(f"simora: sim/ has no scenario for the environment {name}; `simora init -e {name}` writes one")
        return 1
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    env.update({k: v for k, v in home.get("engines", {}).items() if not env.get(k)}, PYTHONPATH=home["root"])

    def one(f):
        return subprocess.run([home["python"], "-m", "simora", "run", str(f)], cwd=project, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    wrong = 0
    with ThreadPoolExecutor(2) as pool:
        for f, r in zip(files, pool.map(one, files)):
            ok, words = verdict(f, r.returncode)
            wrong += not ok
            say(f"{'ok  ' if ok else 'WRONG'} sim/{f.name}: {words}")
            if not ok:
                say((r.stdout + r.stderr).strip()[-2000:])
    alone = [f.name for f in files if not f.stem.endswith("-fail") and f.with_name(f"{f.stem}-fail.yaml") not in files]
    if alone:
        say(f"simora: without a twin that must fail: {', '.join(alone)}")
    return 1 if wrong else 0


def add_to(env, home: dict):
    run = env.VerboseAction(lambda source, target, env: simulate(Path(env.subst("$PROJECT_DIR")), env["PIOENV"], home), "Running sim/ in Simora")
    env.AddCustomTarget("simulate", "buildprog", run, title="Simulate", description="Build, then run sim/ in Simora with the twins")
