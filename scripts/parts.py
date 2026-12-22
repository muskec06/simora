# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The example and spike names of one part of the full scenario run: python3 scripts/parts.py <part> <parts>.

Names are dealt out by their number of scenario pairs, largest first, so the parts take about as long as each other."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parts(n: int, verino: Path) -> list:
    pairs = {}
    for sim in sorted(verino.glob("examples/*/sim")) + sorted(ROOT.glob("spikes/*/sim")):
        name = sim.parent.name
        pairs[name] = pairs.get(name, 0) + len(list(sim.glob("*-fail.yaml")))
    out = [[] for _ in range(n)]
    load = [0] * n
    for name in sorted((k for k in pairs if pairs[k]), key=lambda k: (-pairs[k], k)):
        i = load.index(min(load))
        out[i].append(name)
        load[i] += pairs[name]
    return out


if __name__ == "__main__":
    verino = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino"))
    print(*parts(int(sys.argv[2]), verino)[int(sys.argv[1])])
