# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Small helpers the runner's modules share: durations and the time slice."""
import re

QUANTUM = 0.1   # seconds of virtual time per monitor round trip


def seconds(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([\d.]+)\s*(ms|s)?\s*", str(v))
    if not m:
        raise ValueError(f"not a duration: {v!r}")
    return float(m.group(1)) / (1000.0 if m.group(2) == "ms" else 1.0)
