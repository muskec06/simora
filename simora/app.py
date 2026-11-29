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
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c3-devkitm-1"},
    "esp32": {"label": "ESP32 DevKit", "env": "esp32", "board": {"engine": "qemu", "machine": "esp32"},
              "i2c": "i2c0", "watch": ["GPIO0", "GPIO18", "GPIO25"], "verino": "esp32dev"},
    "blackpill": {"label": "BlackPill F411", "env": "blackpill",
                  "board": {"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1",
                            "systick_hz": 100_000_000},   # Verino runs the F411 at 100 MHz
                  "i2c": "i2c1", "watch": ["PA0", "PC13"], "verino": "blackpill_f411ce"},
}
DEFAULT_PARTS = [{"name": "env", "model": "bme280", "address": 0x76, "set": {"temperature_c": 23.4, "humidity_pct": 48}},
                 {"name": "oled", "model": "ssd1306", "address": 0x3C}]
SAFE_PATH = re.compile(r"^(src|include)/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")


def catalog() -> dict:
    """What the page needs to start a project: boards, their templates, default parts."""
    from .model import catalog as model_catalog
    models = [{"name": m["name"], "bus": m["bus"], "inputs": m["inputs"]} for m in model_catalog()]
    from .hwcatalog import board_data, modules
    return {"t": "catalog", "models": models, "boards": [{"id": k, "label": b["label"], "watch": b["watch"],
                                        "template": (TEMPLATES / f"{k}.cpp").read_text(),
                                        "hw": board_data(b["verino"])} for k, b in BOARDS.items()],
            "modules": modules(), "parts": DEFAULT_PARTS}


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


class Bench:
    """One browser connection: its build, its live session, its assistant. The page's messages and the
    assistant's tools use the same methods, so the model can do only what the user can."""

    def __init__(self, out: Path, pool: BuildPool, put):
        self.out, self.pool, self.put = out, pool, put
        self.sess = self.thread = None
        self.busy = asyncio.Lock()

    async def stop_session(self):
        if self.sess:
            self.sess.stop()
            await asyncio.to_thread(self.thread.join, 30)
            self.sess = self.thread = None

    async def build_run(self, board_id: str, files: dict, parts: list | None, watch=None) -> dict:
        async with self.busy:
            await self.stop_session()
            if board_id not in BOARDS:
                return {"ok": False, "error": f"unknown board {board_id!r}; boards: {', '.join(BOARDS)}"}
            write_project(files or {}, self.out / "project")   # ValueError for files it does not take
            self.put({"t": "build", "state": "running", "board": board_id})
            r = await asyncio.to_thread(self.pool.build, self.out / "project", BOARDS[board_id]["env"],
                                        self.out / "firmware", base=BASE)
            self.put({"t": "build", "state": "done", "ok": r["ok"], "seconds": r["seconds"], "size": r["size"],
                      "compiled": r["compiled"], "log_tail": r["log_tail"][-12:]})
            if not r["ok"]:
                return {"ok": False, "build_log_tail": r["log_tail"][-25:]}
            parts = DEFAULT_PARTS if parts is None else parts
            spec = session_file(board_id, parts, self.out / "firmware" / "firmware.elf", self.out)
            sess = LiveSession(spec, self.out / "run", watch=watch or BOARDS[board_id]["watch"])
            sess.listeners.append(self.put)
            self.sess, self.thread = sess, threading.Thread(target=sess.run_forever, daemon=True)
            self.thread.start()
            return {"ok": True, "build_seconds": r["seconds"], "size": r["size"]}

    async def wait_vt(self, seconds: float):
        """Waits until the session's firmware has run `seconds` more (or ended); returns its new UART lines."""
        if not self.sess:
            return []
        r = self.sess.run
        n0, deadline = len(r.uart), r.vt + seconds
        for _ in range(int(seconds * 40) + 200):
            if r.vt >= deadline or not self.thread.is_alive():
                break
            await asyncio.sleep(0.05)
        return [line for _, line in r.uart[n0:]]

    # --- the assistant's tools (agent.TOOLS) ---
    async def tool_board_info(self, board: str):
        b = BOARDS[board]
        return {"board": board, "label": b["label"], "i2c_bus": b["i2c"], "traced_pins": b["watch"],
                "pins": BOARD_PINS[board], "starter_app": (TEMPLATES / f"{board}.cpp").read_text()}

    async def tool_list_models(self):
        from .model import catalog as model_catalog
        return [{k: m[k] for k in ("name", "bus", "inputs", "modelled", "not_modelled")} for m in model_catalog()]

    async def tool_driver_api(self, name: str):
        from .agent import driver_header
        return driver_header(name)

    async def tool_build_and_run(self, board: str, app_cpp: str, parts: list):
        self.put({"t": "project", "board": board, "files": {"src/app.cpp": app_cpp}, "parts": parts})
        res = await self.build_run(board, {"src/app.cpp": app_cpp}, parts)
        if res.get("ok"):
            res["serial_first_3s"] = await self.wait_vt(3.0)
            if self.sess and self.sess.error:
                res["session_error"] = self.sess.error
        return res

    async def tool_set_input(self, part: str, input: str, value: float):
        if not self.sess:
            return "error: no session running"
        self.sess.set(part, input, value)
        return {"serial_next_2s": await self.wait_vt(2.0)}

    async def tool_press(self, pin: str):
        if not self.sess:
            return "error: no session running"
        self.sess.drive(pin, 0)
        await self.wait_vt(0.3)
        self.sess.drive(pin, 1)
        return {"serial_next_1s": await self.wait_vt(1.0)}

    async def tool_read_serial(self, lines: int = 30):
        if not self.sess:
            return "error: no session running"
        return [line for _, line in self.sess.run.uart[-max(1, min(int(lines), 200)):]]


# Pins the assistant may use per board (from the boards' pinouts; the page traces the watch pins).
BOARD_PINS = {
    "esp32c3": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "free_gpio": [0, 1, 2, 3, 6, 7, 8, 10], "boot_button": 9,
                "rgb_led_ws2812": 8, "avoid": "GPIO12-17 flash, GPIO18/19 USB, GPIO20/21 UART0"},
    "esp32": {"i2c": "I2C0 SDA GPIO21, SCL GPIO22", "free_gpio": [2, 4, 5, 13, 14, 15, 16, 17, 18, 19, 23, 25, 26, 27, 32, 33],
              "boot_button": 0, "dac": [25, 26], "adc1": [32, 33, 34, 35, 36, 39], "avoid": "GPIO6-11 flash, GPIO1/3 UART0"},
    "blackpill": {"i2c": "I2C1 SDA PB7 (23), SCL PB6 (22)", "user_led": "PC13 (45), active low",
                  "key_button": "PA0 (0)", "free_pins": "PA1-PA7 (1-7), PB0-PB1 (16-17), PB12-PB15 (28-31)",
                  "note": "no WS2812 driver on STM32"},
}


async def _workbench(ws, root: Path, pool: BuildPool, limits: Limits, counter: list, model_factory=None):
    from .agent import Agent, default_model
    if limits.active >= limits.max_sessions:
        await ws.send(json.dumps({"t": "end", "reason": "busy", "error": "all sessions are in use; try again later"}))
        return
    limits.active += 1
    counter[0] += 1
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    put = lambda m: loop.call_soon_threadsafe(outbox.put_nowait, m)
    bench = Bench(root / f"bench-{counter[0]}", pool, put)
    agent = Agent(bench, (model_factory or default_model)(), put)

    async def pump():
        while True:
            m = await outbox.get()
            await ws.send(json.dumps(m, separators=(",", ":")))

    async def build_run(m):
        try:
            res = await bench.build_run(m.get("board"), m.get("files") or {}, m.get("parts"), m.get("watch"))
            if not res.get("ok") and res.get("error"):
                put({"t": "error", "error": res["error"]})
        except Exception as ex:   # files refused, parts that fail the scenario checks
            put({"t": "error", "error": str(ex)})

    sender = asyncio.create_task(pump())
    tasks = set()

    def spawn(coro):
        t = asyncio.create_task(coro)
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    try:
        put(dict(catalog(), assistant=agent.model is not None))
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                put({"t": "error", "error": "bad message: not JSON"})
                continue
            if m.get("t") == "build_run":
                spawn(build_run(m))
            elif m.get("t") == "chat":
                put({"t": "chat", "role": "user", "text": str(m.get("text", ""))[:4000]})
                spawn(agent.ask(str(m.get("text", ""))[:4000]))
            elif bench.sess:
                _handle_client_message(bench.sess, raw)
            else:
                put({"t": "error", "error": "no session running: build_run first"})
    except Exception:   # the browser went away
        pass
    finally:
        for t in list(tasks):
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await bench.stop_session()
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
