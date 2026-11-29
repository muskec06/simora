"""Workbench server (S3-05, first slice): edit the app, build it, run it live, in one page.

    python -m simora app [--port 8765] [--max-sessions 4]

Serves the live board page with its code panel at http://127.0.0.1:<port>/ (127.0.0.1 only). On the page's
WebSocket the client sends {"t": "build_run", "board": "esp32c3", "files": {"src/app.cpp": "..."},
"parts": [...], "watch": [...]}: the server builds src/ and include/ in Simora's build base (simora/build.py,
fast rebuilds in fixed slots), then starts a live session of the firmware with those parts and streams it
(docs/live-protocol.md). A new build_run stops the running session first. Only the files under src/ and
include/ are taken; the parts are checked as a scenario's are before anything runs.
"""
import asyncio
import json
import re
import threading
from pathlib import Path

import yaml

from .build import BASE, BuildPool
from .live import LiveSession
from .serve import WEB, Limits, _handle_client_message

TEMPLATES = Path(__file__).parent / "web" / "templates"

# The boards of the first release (docs/plan/S3.md): build env of simora/buildbase, simulated board, I2C bus
# name the parts use, and the pins the page traces and offers as buttons.
BOARDS = {
    "esp32c3": {"label": "ESP32-C3 DevKitM", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"]},
    "esp32": {"label": "ESP32 DevKit", "env": "esp32", "board": {"engine": "qemu", "machine": "esp32"},
              "i2c": "i2c0", "watch": ["GPIO0", "GPIO18", "GPIO25"]},
    "blackpill": {"label": "BlackPill F411", "env": "blackpill",
                  "board": {"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1"},
                  "i2c": "i2c1", "watch": ["PA0", "PC13"]},
}
DEFAULT_PARTS = [{"name": "env", "model": "bme280", "address": 0x76, "set": {"temperature_c": 23.4, "humidity_pct": 48}},
                 {"name": "oled", "model": "ssd1306", "address": 0x3C}]
SAFE_PATH = re.compile(r"^(src|include)/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")


def catalog() -> dict:
    """What the page needs to start a project: boards, their templates, default parts."""
    from .model import catalog as model_catalog
    models = [{"name": m["name"], "bus": m["bus"], "inputs": m["inputs"]} for m in model_catalog()]
    return {"t": "catalog", "models": models, "boards": [{"id": k, "label": b["label"], "watch": b["watch"],
                                        "template": (TEMPLATES / f"{k}.cpp").read_text()} for k, b in BOARDS.items()],
            "parts": DEFAULT_PARTS}


def write_project(files: dict, dest: Path):
    """The client's src/ and include/ files into dest (anything else, or a path with "..", is refused)."""
    if not files or "src/app.cpp" not in files:
        raise ValueError("a project needs src/app.cpp")
    for rel, text in files.items():
        if not SAFE_PATH.match(rel) or ".." in rel.split("/"):
            raise ValueError(f"file {rel!r}: only src/... and include/... names are taken")
        if not isinstance(text, str) or len(text) > 512_000:
            raise ValueError(f"file {rel!r}: text up to 500 KB")
    if dest.exists():
        for p in sorted(dest.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    for rel, text in files.items():
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        (dest / rel).write_text(text)


def session_file(board_id: str, parts: list, firmware: Path, dest: Path) -> Path:
    b = BOARDS[board_id]
    board = dict(b["board"], name=f"workbench-{board_id}")
    board["parts"] = [dict(p, bus=p.get("bus") or b["i2c"]) for p in parts]
    spec = {"board": board, "firmware": str(firmware), "live": True}
    path = dest / "session.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return path


async def _workbench(ws, root: Path, pool: BuildPool, limits: Limits, counter: list):
    if limits.active >= limits.max_sessions:
        await ws.send(json.dumps({"t": "end", "reason": "busy", "error": "all sessions are in use; try again later"}))
        return
    limits.active += 1
    counter[0] += 1
    out = root / f"bench-{counter[0]}"
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    put = lambda m: loop.call_soon_threadsafe(outbox.put_nowait, m)
    cur = {"sess": None, "thread": None}

    async def pump():
        while True:
            m = await outbox.get()
            await ws.send(json.dumps(m, separators=(",", ":")))

    async def stop_session():
        if cur["sess"]:
            cur["sess"].stop()
            await asyncio.to_thread(cur["thread"].join, 30)
            cur["sess"] = cur["thread"] = None

    async def build_run(m):
        await stop_session()
        board_id = m.get("board")
        if board_id not in BOARDS:
            put({"t": "error", "error": f"unknown board {board_id!r}; boards: {', '.join(BOARDS)}"})
            return
        try:
            write_project(m.get("files") or {}, out / "project")
        except ValueError as ex:
            put({"t": "error", "error": str(ex)})
            return
        put({"t": "build", "state": "running", "board": board_id})
        r = await asyncio.to_thread(pool.build, out / "project", BOARDS[board_id]["env"], out / "firmware", base=BASE)
        put({"t": "build", "state": "done", "ok": r["ok"], "seconds": r["seconds"], "size": r["size"],
             "compiled": r["compiled"], "log_tail": r["log_tail"][-12:]})
        if not r["ok"]:
            return
        parts = m.get("parts") if m.get("parts") is not None else DEFAULT_PARTS
        spec = session_file(board_id, parts, out / "firmware" / "firmware.elf", out)
        watch = m.get("watch") or BOARDS[board_id]["watch"]
        try:
            sess = LiveSession(spec, out / "run", watch=watch)
        except Exception as ex:   # the parts did not pass the scenario checks
            put({"t": "error", "error": f"session not started: {ex}"})
            return
        sess.listeners.append(put)
        th = threading.Thread(target=sess.run_forever, daemon=True)
        cur["sess"], cur["thread"] = sess, th
        th.start()

    sender = asyncio.create_task(pump())
    task = None
    try:
        put(catalog())
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                put({"t": "error", "error": "bad message: not JSON"})
                continue
            if m.get("t") == "build_run":
                if task and not task.done():
                    put({"t": "error", "error": "a build is running"})
                    continue
                task = asyncio.create_task(build_run(m))
            elif cur["sess"]:
                _handle_client_message(cur["sess"], raw)
            else:
                put({"t": "error", "error": "no session running: build_run first"})
    except Exception:   # the browser went away
        pass
    finally:
        if task:
            await asyncio.gather(task, return_exceptions=True)
        await stop_session()
        await asyncio.sleep(0.2)
        sender.cancel()
        limits.active -= 1


def _page(connection, request):
    if request.headers.get("Upgrade", "").lower() == "websocket":
        return None
    from websockets.datastructures import Headers
    from websockets.http11 import Response
    if request.path.split("?")[0] not in ("/", "/index.html"):
        return Response(404, "Not Found", Headers([("Content-Length", "0")]), b"")
    body = WEB.read_text().replace("<body>", '<body data-served="1" data-bench="1">', 1).encode()
    return Response(200, "OK", Headers([("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
                                        ("Cache-Control", "no-store")]), body)


def run_app(port: int = 8765, limits: Limits | None = None, root: Path | None = None, slots: int = 2):
    import os
    import websockets
    from .engines import renode
    root = root or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "bench"
    root.mkdir(parents=True, exist_ok=True)
    pool, limits, counter = BuildPool(slots=slots), limits or Limits(), [0]
    if os.environ.get("SIMORA_POOL", "1") != "0":
        renode.POOL = renode.RenodePool(renode.default_exe(), size=1)

    async def main():
        async with websockets.serve(lambda ws: _workbench(ws, root, pool, limits, counter), "127.0.0.1", port,
                                    process_request=_page, max_size=4 * 1024 * 1024):
            print(f"Simora workbench: open http://127.0.0.1:{port}/", flush=True)
            await asyncio.Future()

    asyncio.run(main())
