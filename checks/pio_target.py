# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`pio run -t simulate` in projects without a line of Simora (docs/platformio.md): python3 checks/pio_target.py [case ...]     without a name: all
Each project is copied to an empty folder, gets `simora init` and the one line in platformio.ini, and must end green with its twin. The case `wrong` shows on the Nuvoton
project that the target fails when a twin does not, when the build breaks, when the environment has no scenario and when Simora is not on the computer."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = {"nuvoton": ("nuvoton", "m032se"), "stm32": ("own-stm32", "arduino_blackpill_f411ce"), "nrf52": ("own", "arduino_nrf52840_dk"), "esp32s3": ("own", "arduino_esp32s3"),
         "samd21": ("own-arduino", "zero"), "esp32c3": ("own", "arduino_esp32c3"), "esp32c6": ("own", "idf_esp32c6")}


def pio(copy: Path, env: str, **more) -> tuple:
    clean = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "RENODE", "QEMU_XTENSA", "QEMU_RISCV32", "ESP_EMU")}   # as an IDE starts it
    r = subprocess.run(["pio", "run", "-d", str(copy), "-e", env, "-t", "simulate"], capture_output=True, text=True, env={**clean, **more})
    return r.returncode, r.stdout + r.stderr


def project(spike: str, env: str, t: str) -> Path:
    copy = Path(t) / ("their-project" if env.startswith("idf") else "their project")
    shutil.copytree(ROOT / "spikes" / spike, copy, ignore=shutil.ignore_patterns("sim", ".pio", "out", "gen.py", "build.sh", "setup.c"))
    ini = copy / "platformio.ini"
    ini.write_text(ini.read_text().replace("symlink://../../simora", f"symlink://{ROOT}/simora"))
    r = subprocess.run([sys.executable, "-m", "simora", "init", str(copy), "-e", env], capture_output=True, text=True, cwd=ROOT)
    if r.returncode or "extra_scripts = post:sim/simora_pio.py" not in r.stdout:
        raise SystemExit(f"FAIL {spike} {env}: simora init\n{(r.stdout + r.stderr)[-1500:]}")
    text = ini.read_text()
    line = "extra_scripts = post:sim/simora_pio.py\n"
    ini.write_text(text.replace(f"[env:{env}]\n", f"[env:{env}]\n{line}"))
    return copy


def good(spike: str, env: str) -> list:
    with tempfile.TemporaryDirectory(prefix="simora-pio-") as t:
        code, said = pio(project(spike, env, t), env)
        ok = code == 0 and f"ok   sim/scenario-{env}.yaml: pass" in said and f"ok   sim/scenario-{env}-fail.yaml: fail, as it must" in said
        return [(f"{spike} {env}", ok, said)]


def wrong() -> list:
    out, env = [], "m032se"
    with tempfile.TemporaryDirectory(prefix="simora-pio-") as t:
        copy = project("nuvoton", env, t)
        twin = copy / "sim" / f"scenario-{env}-fail.yaml"
        real = twin.read_text()
        twin.write_text((copy / "sim" / f"scenario-{env}.yaml").read_text())
        code, said = pio(copy, env)
        out.append(("a twin that passes", code != 0 and "WRONG" in said and "pass, but it must fail" in said, said))
        twin.write_text(real.replace("firmware:", "firmwear:"))
        code, said = pio(copy, env)
        out.append(("a twin that cannot run", code != 0 and "could not run" in said, said))
        twin.write_text(real)
        code, said = pio(copy, env, XDG_CACHE_HOME=str(Path(t) / "empty"))
        out.append(("no Simora on this computer", code != 0 and "Simora is not known" in said, said))
        main = copy / "src" / "main.c"
        main.write_text(main.read_text() + "\nbroken\n")
        code, said = pio(copy, env)
        out.append(("a build that breaks", code != 0 and "sim/scenario" not in said and "error" in said, said))
        main.write_text(main.read_text().replace("\nbroken\n", ""))
        for f in (copy / "sim").glob("*.yaml"):
            f.unlink()
        code, said = pio(copy, env)
        out.append(("no scenario for the environment", code != 0 and f"simora init -e {env}" in said, said))
    return out


def main() -> int:
    failed = 0
    for name in sys.argv[1:] or [*CASES, "wrong"]:
        for what, ok, said in wrong() if name == "wrong" else good(*CASES[name]):
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok else f"\n{said[-1500:]}"), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
