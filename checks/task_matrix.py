#!/usr/bin/env python3
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The evaluation tasks' reference apps on other boards: python checks/task_matrix.py [--boards a,b] [--tasks x,y] [--jobs 3] [--json FILE].

The references name their pins as pins::NAME, so the solver can place the same app and parts on every board; the task's own checks grade
the run. That puts each part of the workbench (I2C, SPI, UART, 1-Wire, motors, displays, network) on each board. A board without the
pins for a task is "not offered" with the solver's reason. The failing twins are the tasks' broken apps (`simora eval --selftest`)."""
import argparse, asyncio, json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.evals import load_tasks, run_task, scripted_build  # noqa: E402


# One task for each kind of part and service; --tasks all runs every one.
TASKS = ("thermostat,card-access,encoder-digit,expander-int,keypad-keys,kitchen-scale,fan-tach,motor-speed,modbus-meter,responsive-probe,shift-in,"
         "shift-digit,stepper-index,tm-counter,touch-lamp,web-thermometer,two-sensors-mux,lte-telemetry,belt-jam,room-thermostat,tank-control,"
         "amux-scan,mux-counter,sensor-loss,robust-station,lora-sensor")


async def one(task: dict, board: str, pool: BuildPool) -> tuple:
    """("ok" | "fail" | "none", why)"""
    t = {**task, "board": board, "timeout_s": 1200}   # the default limit is for a model that also thinks
    with tempfile.TemporaryDirectory(prefix="simora-tasks-") as tmp:
        try:
            r = await run_task(t, scripted_build(t, "reference"), Path(tmp), pool)
        except Exception as e:   # the rest goes on
            return "fail", f"{type(e).__name__}: {e}"[:300]
        if not r["built"]:   # the transcript does not carry the reason: ask the bench itself
            bench = Bench(Path(tmp) / "again", pool, lambda m: None)
            try:
                said = str((await bench.build_run(board, {"src/app.cpp": t["reference"]["app"]}, t["reference"]["parts"])).get("error"))
            except ValueError as e:   # the parts do not fit the board
                said = str(e)
            await bench.stop_session()
            return ("fail" if "app.cpp:" in said or said == "None" else "none"), said[:300]
    bad = [c["detail"] for c in r["checks"] if not c["ok"]]
    return ("fail", "; ".join(bad)[:300]) if bad else ("ok", "")


def table(got: dict) -> str:
    """docs/parts.md: for each task its parts, and the boards where it did not pass."""
    boards = sorted({b for v in got.values() for b in v})
    left = sorted(set(BOARDS) - set(boards))
    rows = []
    for t in load_tasks(sorted(got)):
        v = got[t["id"]]
        parts = ", ".join(dict.fromkeys(str(p.get("model") or p.get("type")) for p in t["reference"]["parts"])) or "none"
        rest = [f"{b}: {v.get(b, 'not run')}" for b in boards if v.get(b) != "yes"]
        rows.append(f"| {t['id']} | {parts} | {sum(x == 'yes' for x in v.values())} | {'; '.join(rest)} |")
    return "\n".join(["# Parts checked on every board in the simulator", "",
                      "Written by `python3 checks/task_matrix.py --read LOG... --table docs/parts.md` from the logs of a full run; do not edit. Each task is an app",
                      "that uses the parts; its checks (docs/evals) are the same on every board. Nothing here was compared with real hardware.", "",
                      f"Boards ({len(boards)}): {', '.join(boards)}.", *([f"Not run: {', '.join(left)}."] if left else []), "",
                      "| Task | Parts | Boards that pass | The others |", "|---|---|---:|---|", *rows, ""])


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default=",".join(BOARDS))
    ap.add_argument("--tasks", default=TASKS)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--read", nargs="*", type=Path, help="make the table from the output of earlier runs (Actions logs too) and run nothing")
    ap.add_argument("--table", type=Path, help="write docs/parts.md")
    a = ap.parse_args()
    if a.read:
        got = {}
        for f in a.read:
            for how, board, task in re.findall(r"^(?:\S+Z )?(ok|FAIL|none) +(\S+) (\S+) \(\d+ s\)", f.read_text(errors="replace"), re.M):
                got.setdefault(task, {})[board] = {"ok": "yes", "FAIL": "fails", "none": "not offered"}[how]
        a.table.write_text(table(got))
        return 0
    pool, gate, result, t0 = BuildPool(slots=1), asyncio.Semaphore(a.jobs), {}, time.time()

    async def go(board, task):
        async with gate:
            how, why = await one(task, board, pool)
        result.setdefault(board, {})[task["id"]] = [how, why]
        print(f"{ {'ok': 'ok  ', 'fail': 'FAIL', 'none': 'none'}[how] } {board} {task['id']} ({time.time() - t0:.0f} s)" + (f"\n       {why}" if why else ""), flush=True)
    await asyncio.gather(*(go(b, t) for b in a.boards.split(",") for t in load_tasks(None if a.tasks == "all" else a.tasks.split(","))))
    if a.json:
        a.json.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    n = {h: sum(v[0] == h for b in result.values() for v in b.values()) for h in ("ok", "fail", "none")}
    print(f"tasks: {n['ok']} ok, {n['fail']} failed, {n['none']} not offered")
    return 1 if n["fail"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
