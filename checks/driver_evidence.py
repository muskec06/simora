# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Checks the `sim` evidence of every driver in verino-drivers against the scenarios in this checkout.

For each drivers/<name>/library.json with verino.level == "sim": every verino.sim[] entry must name an example
that exists (Verino examples/<example> or Simora spikes/<example>) with the named scenario file and its
`-fail` twin, every model it lists must exist in models/, and the driver must be mentioned in the example's
platformio.ini (lib_deps). The scenario run itself is checks/verino_examples.py.

    VERINO_DIR=../verino VERINO_DRIVERS_DIR=../verino-drivers python3 checks/driver_evidence.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(drivers: Path, verino: Path) -> list:
    problems = []
    for lib in sorted(drivers.glob("drivers/*/library.json")):
        name = lib.parent.name
        v = json.loads(lib.read_text()).get("verino", {})
        if v.get("level") != "sim":
            continue
        entries = v.get("sim") or []
        if not entries:
            problems.append(f"{name}: level sim without sim evidence")
        for e in entries:
            ex = e.get("example", "")
            base = next((b for b in (verino / "examples" / ex, ROOT / "spikes" / ex) if b.is_dir()), None)
            if base is None:
                problems.append(f"{name}: example {ex!r} not found")
                continue
            sc = base / "sim" / e.get("scenario", "")
            if not sc.is_file():
                problems.append(f"{name}: {sc.relative_to(base.parent.parent)} missing")
            elif not sc.with_name(sc.stem + "-fail.yaml").is_file():
                problems.append(f"{name}: {sc.stem}-fail.yaml missing")
            ini = base / "platformio.ini"
            if ini.is_file() and f"/{name}" not in ini.read_text() and name != "ws2812":
                problems.append(f"{name}: not in {ex}/platformio.ini")
            for m in e.get("models", {}):
                if not (ROOT / "models" / f"{m}.yaml").is_file():
                    problems.append(f"{name}: model {m!r} missing")
    return problems


def main() -> int:
    verino = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino")).resolve()
    drivers = Path(os.environ.get("VERINO_DRIVERS_DIR", ROOT.parent / "verino-drivers")).resolve()
    problems = check(drivers, verino)
    for p in problems:
        print("FAIL", p)
    print("driver evidence:", "FAIL" if problems else "ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
