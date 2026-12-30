# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The example and spike names of one part of the full scenario run: python3 scripts/parts.py <part> <parts>.

Names are dealt out by their estimated seconds, largest first, each to the part that is done first with it, so the parts take about as long as each
other. An ESP-IDF build costs less in a part that has built its kind already (checks/one_folder.py), so names of a kind gather."""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
from one_folder import is_idf, kind  # noqa: E402

FIRST, AGAIN = 65, 25   # seconds of an ESP-IDF build on Actions: the first of its kind, the next ones (2026-12-30)
PAIR = 15               # of anything else: a build for the STM32 and a third of a run


def work(ex: Path) -> tuple:
    """(scenario pairs, kinds of the ESP-IDF builds) of an example or spike."""
    envs = {}
    for y in ex.glob("sim/*.yaml"):
        text = y.read_text()
        for fw in re.findall(r"^firmware:\s*(\S+)", text, re.M):
            env = Path(fw).parts[-2]
            if "python -m simora build" not in text and is_idf(ex, env):   # those go to a folder of their own
                envs[env] = kind(ex, env)
    return len(list(ex.glob("sim/*-fail.yaml"))), list(envs.values())


def parts(n: int, verino: Path) -> list:
    todo = {}
    for sim in sorted(verino.glob("examples/*/sim")) + sorted(ROOT.glob("spikes/*/sim")):
        pairs, kinds = work(sim.parent)
        if pairs:
            old = todo.get(sim.parent.name, (0, []))
            todo[sim.parent.name] = (old[0] + pairs, old[1] + kinds)
    out, load, seen = [[] for _ in range(n)], [0] * n, [set() for _ in range(n)]

    def cost(name, i):
        pairs, kinds = todo[name]
        return pairs * PAIR + len(kinds) * AGAIN + len(set(kinds) - seen[i]) * (FIRST - AGAIN)
    empty = {name: todo[name][0] * PAIR + len(todo[name][1]) * AGAIN for name in todo}
    for name in sorted(todo, key=lambda k: (-empty[k], k)):
        i = min(range(n), key=lambda i: (load[i] + cost(name, i), i))
        load[i] += cost(name, i)
        seen[i] |= set(todo[name][1])
        out[i].append(name)
    return out


if __name__ == "__main__":
    verino = Path(os.environ.get("VERINO_DIR", ROOT.parent / "verino"))
    print(*parts(int(sys.argv[2]), verino)[int(sys.argv[1])])
