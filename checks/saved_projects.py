# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Saved projects built without Simora, for every board: python checks/saved_projects.py [--example thermostat] [--boards a,b].

Packs the example as the page's Save does, unzips it in a new folder and runs PlatformIO there, as a person with their own clones of Verino
would. The twin is the first board's project without one of its drivers: it must not build. Needs PlatformIO and Verino (scripts/env.sh)."""
import argparse, io, re, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS, EXAMPLE_LIST, EXAMPLES  # noqa: E402
from simora.projectzip import pack  # noqa: E402


def build(board: str, example: dict, broken: bool = False) -> tuple:
    """(built, the errors of the compiler)."""
    files = {"src/app.cpp": (EXAMPLES / example["file"]).read_text(), **{k: (EXAMPLES / v).read_text() for k, v in example.get("web", {}).items()}}
    with tempfile.TemporaryDirectory(prefix="simora-saved-") as tmp:
        zipfile.ZipFile(io.BytesIO(pack(board, files, example["parts"]))).extractall(tmp)
        ini = Path(tmp) / "platformio.ini"
        if broken:
            text, n = re.subn(r"^  symlink://\$\{sysenv\.VERINO_DRIVERS_DIR\}.*\n", "", ini.read_text(), count=1, flags=re.M)
            assert n == 1, "the twin has no driver to remove"
            ini.write_text(text)
        r = subprocess.run(["pio", "run"], cwd=tmp, capture_output=True, text=True, errors="replace", timeout=1500)
        elf = Path(tmp) / ".pio" / "build" / BOARDS[board]["env"] / "firmware.elf"
        ok = r.returncode == 0 and elf.exists() and elf.stat().st_size > 10000
        return ok, [x[:200] for x in (r.stdout + r.stderr).splitlines() if "rror" in x][:4]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--example", default="thermostat")
    ap.add_argument("--boards", default="")
    a = ap.parse_args()
    example = next(e for e in EXAMPLE_LIST if e["id"] == a.example)
    boards = [b for b in BOARDS if b in (a.boards.split(",") if a.boards else example["boards"])]
    assert boards, "no board"
    bad = 0
    for board, broken in [(b, False) for b in boards] + [(boards[0], True)]:
        t0 = time.time()
        built, errors = build(board, example, broken)
        good = built != broken
        bad += not good
        print(f"{'ok  ' if good else 'FAIL'} {board}{' without a driver' if broken else ''} ({time.time() - t0:.0f} s)"
              + ("" if good else "\n       " + "\n       ".join(errors or ["it built"])), flush=True)
    print(f"projects: {len(boards)} boards and a twin, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
