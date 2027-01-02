# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""docs/libraries.md: the libraries of spikes/libraries as the runs show them. A library gets a "yes" when its steps pass and, in a second run whose parts have
other inputs (or are not there), it reports something else. Build the spike first (pio run in spikes/libraries).
    python3 checks/libraries.py [--check]      three runs at a time; --check compares, writes nothing"""
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPIKE, OUT = ROOT / "spikes" / "libraries", ROOT / "docs" / "libraries.md"
sys.path.insert(0, str(SPIKE))
from gen import BOARDS, GAPS, SKETCHES, known, scenario  # noqa: E402

END = "{uart: '^LIB end$', within: 29s, new: false}"


def run(board, sketch, steps, wrong=()):
    """(exit code of simora run, its report's serial lines)"""
    with tempfile.TemporaryDirectory() as d:
        file = Path(d) / "scenario.yaml"
        file.write_text(scenario(board, sketch, steps, wrong, SPIKE / ".pio" / "build"))
        code = subprocess.run([sys.executable, "-m", "simora", "run", str(file), "--out", d], cwd=ROOT, capture_output=True).returncode
        log = Path(d) / "uart.log"
        return code, log.read_text(errors="replace").splitlines() if log.exists() else []


def said(lib, lines) -> bool:
    line = next(e for e in lib.expects() if "'^LIB " in e)
    return any(re.search(re.search(r"uart: '(.*?)'", line)[1], x) for x in lines)


def judge(board, sketch):
    """library -> "yes" or what is wrong"""
    libs = known(board, sketch)
    jobs = [(board, sketch, [e for lib in libs for e in lib.expects()] + [END]), (board, sketch, [END], [lib.name for lib in libs]),
            *((board, sketch, [END.replace("end$", lib.name), *lib.other_steps]) for lib in libs if lib.other_steps)]
    good, other, *steps = [run(*j) for j in jobs]
    fails = {lib.name: code == 1 for lib, (code, _) in zip([lib for lib in libs if lib.other_steps], steps)}
    return {lib.name: "**no**" if not said(lib, good[1]) or lib.steps and good[0] else
            "yes" if fails.get(lib.name, not said(lib, other[1]) and "LIB end" in other[1]) else "**twin passes**" for lib in libs}


def main() -> int:
    with ThreadPoolExecutor(3) as pool:
        got = dict(zip(pairs := [(b, s) for b in BOARDS for s in SKETCHES if known(b, s)], pool.map(lambda p: judge(*p), pairs)))
    names = [BOARDS[b][5] for b in BOARDS]
    rows, notes = [], []
    for sketch, libs in SKETCHES.items():
        for lib in libs:
            package, version = lib.package.rsplit("@", 1)
            rows.append(f"| {package} | {version} | {lib.model or '-'} | {lib.what} | " + " | ".join(got.get((b, sketch), {}).get(lib.name, "no") for b in BOARDS) + " |")
            for why in dict.fromkeys(GAPS[b, lib.name] for b in BOARDS if (b, lib.name) in GAPS):
                notes.append(f"- {package}, {' and '.join(BOARDS[b][5] for b in BOARDS if GAPS.get((b, lib.name)) == why)}: {why}.")
    bad = [f"{b} {n}: {v}" for (b, _), libs in got.items() for n, v in libs.items() if v != "yes"]
    text = "\n".join(["# Known libraries, unchanged", "",
                      "Written by `python3 checks/libraries.py` from runs of spikes/libraries: libraries of PlatformIO's registry as they are, in Arduino sketches without Verino, each",
                      "with the part it is for. \"yes\": the library reports what the scenario set (or the part holds what the library wrote), and with other inputs, or without the",
                      "part, it reports something else. Nothing here was compared with real hardware. The libraries are fetched for the build; none is part of Simora.", "",
                      f"| Library | Version | Part | What it does | {' | '.join(names)} |", "| --- | --- | --- | --- |" + " --- |" * len(names), *rows, "", *notes]) + "\n"
    for b in bad:
        print("FAIL", b)
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            bad.append("text")
            print(f"{OUT.name} is not what the runs show: python3 checks/libraries.py")
    else:
        OUT.write_text(text)
    print(f"{sum(v == 'yes' for libs in got.values() for v in libs.values())} yes, {len(GAPS)} known gaps, {len(bad)} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
