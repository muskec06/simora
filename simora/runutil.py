# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Small helpers the runner's modules share: durations and the time slice."""
import random
import re
import socket

QUANTUM = 0.1   # seconds of virtual time per monitor round trip


def free_port() -> int:
    """A TCP port for an engine to listen on. Below the range that the system gives to outgoing connections (32768 and up on Linux): one from
    there can be taken by another program before the engine has started, and QEMU then ends with "Could not set up host forwarding rule"."""
    for _ in range(100):
        port = random.randrange(20000, 32000)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError("no free TCP port between 20000 and 32000")


def clock_ms(clock: dict) -> int:
    """The scenario's `clock` as the value of millis() at the start of main(): so long before 2^32 ms or 2^32 us."""
    (what, left), = clock.items()
    turn = 2**32 if what == "millis_turns_in" else 2**32 // 1000
    ms = turn - round(seconds(left) * 1000)
    if ms < 0:
        raise ValueError(f"clock.{what}: at most {turn / 1000:.0f} s")
    return ms


def seconds(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([\d.]+)\s*(ms|s)?\s*", str(v))
    if not m:
        raise ValueError(f"not a duration: {v!r}")
    return float(m.group(1)) / (1000.0 if m.group(2) == "ms" else 1.0)


def board_pins(board: dict) -> set:
    """Every pin that a part of the board hangs on: none of them is the chip select of a missing part."""
    out = set()
    for p in [*board.get("parts", ()), *board.get("gpio_parts", ())]:
        out |= {v for v in (*[p.get(k) for k in ("pin", "cs", "dc")], *(p.get("pins") or {}).values(), *(p.get("lines") or {}).values()) if isinstance(v, str)}
    return out
