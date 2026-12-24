# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench's first examples on every board they are offered for: python checks/example_try.py [--examples a,b] [--boards a,b] [--no-twins].

Builds each example as the page does, does what its hints say (simora/appexamples.py `try`) and looks for the promised serial line. Its twin
has the line that uses the input replaced, and must not show the promised line. Needs the engines and Verino (scripts/env.sh). Hints that the
page itself must prove (HTTP answers, the device's page) are in checks/web_page.py hints."""
import argparse, asyncio, json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import EXAMPLE_LIST, EXAMPLES  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.serve import _handle_client_message  # noqa: E402

TWINS = {   # example -> (the line that uses the input, the same line without it)
    "blink_knob": ("knob.read_raw().value_or(0)", "2048u"),
    "button_lamp": ("const bool low = !button.read();", "const bool low = false;"),
    "servo_knob": ("knob.read_raw().value_or(2048)", "2048u"),
    "thermostat": ("const float t = m->temperature_c;", "const float t = 20.5f; (void)m;"),
    "data_logger": ("if (kept[i] > hi) hi = kept[i];", ""),
    "motion_light": ("mv < 1500", "mv < 100"),
}


async def attempt(example: dict, board: str, app: str, pool: BuildPool) -> tuple:
    """(what each hint showed, why the run did not start)."""
    with tempfile.TemporaryDirectory(prefix="simora-try-") as tmp:
        bench = Bench(Path(tmp), pool, lambda m: None)
        try:
            r = await bench.build_run(board, {"src/app.cpp": app}, [dict(p) for p in example["parts"]])
            if not r["ok"]:
                return [], str(r.get("errors") or r.get("error") or r)[:300]
            await bench.wait_vt(2.0)
            shown = []
            for h in example["try"]:
                n = len(bench.sess.run.uart)
                for m in h["do"]:
                    if "wait" in m:
                        await bench.wait_vt(m["wait"] / 1000)
                    else:
                        _handle_client_message(bench.sess, json.dumps(m))
                await bench.wait_vt(2.5)
                shown.append(any(re.search(h["see"]["serial"], line) for _, line in bench.sess.run.uart[n:]))
            return shown, bench.sess.error or ""
        finally:
            await bench.stop_session()


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--examples", default=",".join(TWINS))
    ap.add_argument("--boards", default="")
    ap.add_argument("--no-twins", action="store_true")
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    boards, pool, gate, failed = set(filter(None, a.boards.split(","))), BuildPool(), asyncio.Semaphore(a.jobs), []

    async def one(e, board):
        app = (EXAMPLES / e["file"]).read_text()
        async with gate:
            t0 = time.time()
            shown, why = await attempt(e, board, app, pool)
            ok, text = bool(shown) and all(shown) and not why, f"{shown} {why}"
            if ok and not a.no_twins:
                old, new = TWINS[e["id"]]
                assert app.count(old) == 1, f"{e['id']}: the twin's line is gone"
                got, why = await attempt(e, board, app.replace(old, new), pool)
                ok, text = bool(got) and not all(got) and not why, f"twin {got} {why}"
            print(f"{'ok  ' if ok else 'FAIL'} {e['id']} {board} {time.time() - t0:.0f} s{'' if ok else ': ' + text}", flush=True)
            if not ok:
                failed.append((e["id"], board))
    jobs = [one(e, b) for e in EXAMPLE_LIST if e["id"] in a.examples.split(",") for b in e["boards"] if not boards or b in boards]
    await asyncio.gather(*jobs)
    print(f"examples: {len(jobs)} pairs, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
