# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A sleeping ESP32 costs no computer time: python checks/sleep_pace.py [--boards esp32,esp32c3,esp32s3] (patch 0029, phase 29/04).

How many device seconds a real second gives when nothing holds the session back, ten device seconds after the start:
  light     the example battery_logger: a measurement every 5 s, light sleep between them
  deep      an app that starts, says a line and sleeps deeply for 8 s (every start of the chip computes for up to 0.4 s, which is slow on the ESP32)
  waiting   battery_logger with vr::delay_ms in place of the sleep, the measure for the other two: at least SHARE of its pace, and FAST at any rate
  twin      battery_logger that computes instead of sleeping: the check must see it"""
import argparse, asyncio, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checks.net_pace import pace  # noqa: E402
from simora.appboards import EXAMPLE_LIST, EXAMPLES  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402

FAST, SHARE = 2.0, 0.5
ASLEEP = "vr::sleep::light(kEvery, pins::SHOW, false)"
SPIN = "for (uint32_t t = vr::millis(); vr::millis() - t < kEvery;) {}"
DEEP = '''#include <verino.h>
#include <verino_sleep.h>
VR_APP() {
  vr::log::info("UP");
  vr::delay_ms(20);
  vr::sleep::deep(8000);
}
'''


async def build(board: str, app: str, parts: list, out: Path) -> Path:
    b = Bench(out, BuildPool(slots=1), lambda m: None)
    r = await b.build_run(board, {"src/app.cpp": app}, [dict(p) for p in parts])
    await b.stop_session()
    if not r["ok"]:
        raise SystemExit(f"{board}: {r}")
    return b.out / "session.yaml"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default="esp32,esp32c3,esp32s3")
    e = next(x for x in EXAMPLE_LIST if x["id"] == "battery_logger")
    app, bad = (EXAMPLES / e["file"]).read_text(), 0
    assert ASLEEP in app
    for board in ap.parse_args().boards.split(","):
        got = {}
        for name, src, parts in (("waiting", app.replace(ASLEEP, "vr::delay_ms(kEvery)"), e["parts"]), ("light", app, e["parts"]), ("deep", DEEP, []),
                                 ("twin", app.replace(ASLEEP, SPIN), e["parts"])):
            with tempfile.TemporaryDirectory(prefix="simora-pace-") as tmp:
                spec = asyncio.run(build(board, src, parts, Path(tmp) / "b"))
                got[name], _ = pace(spec, Path(tmp) / name, realtime=False)
            least = max(FAST, SHARE * got["waiting"]) if name != "deep" else FAST
            ok = (got[name] >= least) != (name == "twin")
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {board} {name}: {got[name]:.2f} device seconds a second", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
