# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""An ESP32 app with a network keeps real time in a workbench session: python checks/net_pace.py [--boards esp32,esp32c3,esp32s3].

The http_client example on QEMU, ten device seconds after the start. Three runs a board:
  session   a person's session: at least 0.9 of real time (the engine's idle waits, patches 0026 and 0027)
  unpaced   nothing holds the session back: the chip's clock still does not outrun the host's, or its timeouts would end before a server answered
  twin      the page's side takes 80 ms for each slice of 50 ms: nothing can make up for that, so the check must see it"""
import argparse, asyncio, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.appboards import EXAMPLE_LIST, EXAMPLES  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.live import LiveSession  # noqa: E402

LEAST, MOST, FROM, TO = 0.9, 1.02, 4.0, 14.0   # MOST: 0.1 s of ten that the engine may make up for, and the clocks' reading


def pace(spec: Path, out: Path, realtime: bool = True, slow_s: float = 0.0) -> tuple:
    """(device seconds per real second, an answer of the server was logged)."""
    s = LiveSession(spec, out)
    s.run.realtime = realtime
    if slow_s:
        s.listeners.append(lambda m: time.sleep(slow_s) if m["t"] == "tick" else None)
    t = threading.Thread(target=s.run_forever, daemon=True)
    t.start()
    at = []
    for want in (FROM, TO):
        while s.run.vt < want and t.is_alive():
            time.sleep(0.005)
        at.append((s.run.vt, time.monotonic()))
    s.stop()
    t.join(30)
    if s.error:
        raise SystemExit(f"the session ended: {s.error}")
    return (at[1][0] - at[0][0]) / (at[1][1] - at[0][1]), any("HTTP /api/led: status 404" in line for _, line in s.run.uart)


async def build(board: str, out: Path) -> Path:
    e = next(x for x in EXAMPLE_LIST if x["id"] == "http_client")
    b = Bench(out, BuildPool(slots=1), lambda m: None)
    r = await b.build_run(board, {"src/app.cpp": (EXAMPLES / e["file"]).read_text()}, e["parts"])
    await b.stop_session()
    if not r["ok"]:
        raise SystemExit(f"{board}: {r}")
    return b.out / "session.yaml"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default="esp32,esp32c3,esp32s3")
    bad = 0
    for board in ap.parse_args().boards.split(","):
        with tempfile.TemporaryDirectory(prefix="simora-pace-") as tmp:
            spec = asyncio.run(build(board, Path(tmp) / "b"))
            for name, args, good in (("session", {}, lambda p: LEAST <= p <= MOST), ("unpaced", {"realtime": False}, lambda p: LEAST <= p <= MOST),
                                     ("twin", {"slow_s": 0.08}, lambda p: p < LEAST)):
                p, answered = pace(spec, Path(tmp) / name, **args)
                ok = good(p) and answered
                bad += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {board} {name}: {p:.3f} of real time{'' if answered else ', no answer from the server'}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
