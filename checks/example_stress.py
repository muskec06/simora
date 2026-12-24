# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora stress` over what the workbench shows a beginner: the starter project and every example with a part on a bus, on one board per engine.

    python3 checks/example_stress.py [--examples starter,thermostat] [--boards esp32c3,esp32c6,blackpill] [--table docs/example-faults.md]
"""
import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS, EXAMPLE_LIST, EXAMPLES, TEMPLATES  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402


async def one(board: str, files: dict, parts: list, pool: BuildPool) -> dict:
    with tempfile.TemporaryDirectory(prefix="simora-stress-") as tmp:
        bench = Bench(Path(tmp), pool, lambda m: None)
        try:
            r = await bench.build_run(board, files, parts)
            if not r["ok"]:
                return {"result": "error", "error": str(r.get("errors") or r.get("error"))[:200]}
            await bench.wait_vt(1.0)
            res = await bench.tool_try_failures()
            return res if isinstance(res, dict) else {"result": "error", "error": res}
        finally:
            await bench.stop_session()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", default="")
    ap.add_argument("--boards", default="esp32c3,esp32c6,blackpill")
    ap.add_argument("--table", type=Path)
    a = ap.parse_args()
    pool, rows, bad = BuildPool(), [], 0
    todo = [{"id": "starter", "parts": None, "boards": list(BOARDS)}] + [e for e in EXAMPLE_LIST if any("model" in p for p in e["parts"])]
    for e in todo:
        if a.examples and e["id"] not in a.examples.split(","):
            continue
        for board in a.boards.split(","):
            if board not in e["boards"]:
                continue
            if e["id"] == "starter":
                files, parts = {"src/app.cpp": (TEMPLATES / f"{BOARDS[board].get('template', board)}.cpp").read_text()}, None
            else:
                files, parts = {"src/app.cpp": (EXAMPLES / e["file"]).read_text()}, [dict(p) for p in e["parts"]]
                if e.get("web"):
                    files.update({name: (EXAMPLES / f).read_text() for name, f in e["web"].items()})
            res = asyncio.run(one(board, files, parts, pool))
            why = res.get("error") or "; ".join(f"{t['what']}: {t['result']} ({t.get('text', '')})" for t in res["trials"] if t["result"] != "ok")
            bad += res["result"] in ("fail", "error")
            print(f"{'FAIL' if res['result'] in ('fail', 'error') else 'ok  '} {e['id']} {board}: {res['result']}" + (f"\n     {why}" if why else ""), flush=True)
            rows.append(f"| {e['id']} | {board} | {res['result']} | {why} |")
    print(f"examples under stress: {len(rows)}, {bad} failed")
    if a.table:
        a.table.write_text("\n".join(["# The workbench's examples when something fails", "", "Written by `python3 checks/example_stress.py --table docs/example-faults.md`; do not edit. What the words mean: docs/stress.md.",
                                      "Simulated boards only; nothing here was compared with real hardware.", "", "| Example | Board | Result | What was found |", "|---|---|---|---|", *rows, ""]))
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
