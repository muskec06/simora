#!/usr/bin/env python3
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Progress summary from docs/STATUS.md, the model proofs and the scenario files (raw data for reports)."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    phase, steps = None, {}
    for line in (ROOT / "docs/STATUS.md").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"## (Phase \d+)", line):
            phase = m.group(1)
        elif phase and (m := re.match(r"\| \[([^\]]+)\]\([^)]*\) \| ([^|]+?) \|", line)):
            steps.setdefault(phase, []).append(m.groups())
    for name, rows in steps.items():
        done = sum(s.startswith("done") for _, s in rows)
        nxt = next((f"{n} ({s})" for n, s in rows if s.startswith(("pending", "partial"))), "none")
        print(f"{name}: {done}/{len(rows)} steps done, next: {nxt}")
    out = subprocess.run([sys.executable, "-m", "simora", "models", "--json"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode == 0:
        models = json.loads(out.stdout)
        print("models:", ", ".join(f"{n} {p}" for p, n in Counter(m["proof"]["tier"] for m in models).most_common()))
    twins = list(ROOT.glob("spikes/*/sim/*-fail.yaml"))
    print(f"spikes: {len({t.parent for t in twins})} with scenarios, {len(twins)} failing twins")


if __name__ == "__main__":
    main()
