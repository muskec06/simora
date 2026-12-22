# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""CPU seconds used by an engine process and its children (Linux /proc), for cost per session (S3-01)."""
import os
from pathlib import Path


def tree_cpu_s(pid: int):
    """User + system CPU seconds of pid and every descendant still running; None where /proc is missing."""
    proc = Path("/proc")
    if not proc.exists():
        return None
    tick = os.sysconf("SC_CLK_TCK")
    stats = {}
    for d in proc.iterdir():
        if d.name.isdigit():
            try:
                f = (d / "stat").read_text().rsplit(")", 1)[1].split()
            except OSError:
                continue
            stats[int(d.name)] = (int(f[1]), int(f[11]) + int(f[12]))   # ppid, utime + stime
    total, todo = 0, [pid]
    while todo:
        p = todo.pop()
        if p in stats:
            total += stats[p][1]
            todo += [c for c, (pp, _) in stats.items() if pp == p]
    return round(total / tick, 2)
