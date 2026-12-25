# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How long a newcomer waits between "Build & run" and the first serial line, with an empty build store and the toolchain installed.

    python3 checks/first_run.py [--boards a,b] [--table docs/speed.md]

One board at a time, each in a build folder of its own: the starter project for the first time, then with one changed line, then the
same again, and on the ESP boards the first app with Wi-Fi. The seconds of a build are split where PlatformIO's output changes: prepare (configuration), compile, link."""
import argparse, asyncio, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS, DEFAULT_PARTS, EXAMPLES, TEMPLATES  # noqa: E402
from simora.appparts import resolve_parts  # noqa: E402
from simora.appsession import write_project  # noqa: E402
from simora.bench import Bench, prepare  # noqa: E402
from simora.build import BASE, BuildPool  # noqa: E402

FAMILIES = ["blackpill", "nucleo_c071rb", "nucleo_h743zi", "nrf52840_dk", "mimxrt1064_evk", "esp32", "esp32s3", "esp32c3", "esp32c5", "esp32c6"]


def build(board: str, app: str, pool: BuildPool, tmp: Path, parts=DEFAULT_PARTS) -> dict:
    p = prepare(board, {"src/app.cpp": app}, resolve_parts(board, parts))
    write_project(p["files"], tmp / "project")
    t0, steps = time.monotonic(), []
    r = pool.build(tmp / "project", p["env"], tmp / "firmware", base=BASE, progress=lambda step, n, first: steps.append((time.monotonic(), step)))
    if not r["ok"]:
        raise RuntimeError(f"{board}: {(r['errors'] or r['log_tail'])[:3]}")
    end, parts = time.monotonic(), dict.fromkeys(("prepare", "compile", "link"), 0.0)
    for (t, step), (after, _) in zip(steps, [*steps[1:], (end, "")]):
        parts[step] += after - t
    return {"total": end - t0, "files": r["compiled"], **parts}


async def first_line(board: str, app: str, pool: BuildPool) -> float:
    """Seconds from the click to the first serial line when the firmware is kept: the start of the engine and of the firmware."""
    with tempfile.TemporaryDirectory(prefix="simora-first-") as tmp:
        bench = Bench(Path(tmp), pool, lambda m: None)
        t0 = time.monotonic()
        try:
            r = await bench.build_run(board, {"src/app.cpp": app}, [dict(p) for p in DEFAULT_PARTS])
            if not r["ok"]:
                raise RuntimeError(f"{board}: {r}")
            while not bench.sess.run.uart:
                if time.monotonic() - t0 > 120:
                    raise RuntimeError(f"{board}: no serial output in 120 s")
                await asyncio.sleep(0.02)
            return time.monotonic() - t0
        finally:
            await bench.stop_session()


def table(rows: dict) -> str:
    head = ["# Time to the first run", "",
            f"Written by `python3 checks/first_run.py --table docs/speed.md` on a machine with {os.cpu_count()} cores; do not edit. Seconds of the starter project with",
            "the toolchain installed. First build: an empty build store; next to it the parts of that time and the files compiled. One line changed: the",
            "usual build while working. First Wi-Fi project: the MQTT example after that. Start: from the click to the first serial line when the firmware is already built.", "",
            "| Board | First build | prepare | compile | link | Files | One line changed | First Wi-Fi project | Start |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    return "\n".join(head + [f"| {BOARDS[b].get('label', b)} | {f['total']:.0f} | {f['prepare']:.0f} | {f['compile']:.0f} | {f['link']:.0f} | {f['files']} | "
                             f"{c['total']:.1f} | {f'{w["total"]:.1f}' if w else ''} | {s:.1f} |" for b, (f, c, w, s) in rows.items()] + [""])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default=",".join(FAMILIES))
    ap.add_argument("--table", type=Path)
    a = ap.parse_args()
    rows = {}
    for board in a.boards.split(","):
        with tempfile.TemporaryDirectory(prefix="simora-first-") as tmp:
            pool = BuildPool(Path(tmp) / "store", slots=1)
            app = (TEMPLATES / f"{BOARDS[board].get('template', board)}.cpp").read_text()
            first = build(board, app, pool, Path(tmp))
            changed = build(board, app + "\nstatic const int changed = 1;\nint changed_line() { return changed; }\n", pool, Path(tmp))
            wifi = build(board, (EXAMPLES / "wifi_mqtt.cpp").read_text(), pool, Path(tmp), [{"name": "lamp", "type": "led"}, *DEFAULT_PARTS]) \
                if board in ("esp32", "esp32s3", "esp32c3") else None
            rows[board] = first, changed, wifi, asyncio.run(first_line(board, app, pool))
        print(f"{board}: first {first['total']:.1f} s (prepare {first['prepare']:.1f}, compile {first['compile']:.1f}, link {first['link']:.1f}, "
              f"{first['files']} files), one line {changed['total']:.1f} s, "
              f"{f'first Wi-Fi project {wifi["total"]:.1f} s, ' if wifi else ''}start {rows[board][3]:.1f} s", flush=True)
    if a.table:
        a.table.write_text(table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
