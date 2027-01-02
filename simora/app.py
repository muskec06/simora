# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Workbench server (S3-05, first slice): edit the app, build it, run it live, in one page.

    python -m simora app [--port 8765] [--max-sessions 4]

Serves the live board page with its code panel at http://127.0.0.1:<port>/ (127.0.0.1 only). On the page's
WebSocket the client sends {"t": "build_run", "board": "esp32c3", "files": {"src/app.cpp": "..."},
"parts": [...], "watch": [...]}: the server builds src/ and include/ in Simora's build base (simora/build.py,
fast rebuilds in fixed slots), then starts a live session of the firmware with those parts and streams it
(docs/live-protocol.md). A new build_run stops the running session first. Only the files under src/ and
include/ are taken; the parts are checked as a scenario's are before anything runs.
The source decides the services: vr::net (broker and HTTP stub), vr::ble (the phone), vr::Can (the page is
the other CAN node; ESP32 boards, Nucleo-F446RE/L476RG, Blue Pill), vr::modbus::Master (an energy meter on
the UART of its vr::UartBus{N, ...}).
An app that names pins::CAN, pins::UART_RS485 or pins::RS485_DE gets them in include/pins.h from Verino's can
and modbus examples for the board (DevKit and Nucleo boards; module boards write their own).
"""
import asyncio
import base64
import json
import os
import shutil
import threading
import time
from pathlib import Path
from . import projectzip
from .build import BuildPool
from .engines.renode import EngineError
from .serve import Limits, _handle_client_message, page
from .appboards import TEMPLATES, EXAMPLES, EXAMPLE_LIST, BOARDS, DEFAULT_PARTS, catalog, BOARD_PINS  # noqa: F401 (public names of this module)
from .appparts import pin_id, resolve_parts  # noqa: F401 (public names of this module)
from .appsession import SAFE_PATH, write_project, web_assets, wants_network, wants_ble, wants_update, CAN_PLATFORMS, WORKBENCH_METER, BUS_PIN_BOARDS, BUS_PIN_NAMES, BUS_PIN_FROM, bus_pins, bus_taken, wants_buses, WORKBENCH_MODEM, bus_pin_source, server_port, session_file  # noqa: F401 (public names of this module)
from .bench import Bench  # noqa: F401 (public names of this module)


OF_THE_WORKBENCH = ("offer_update", "chat", "project_pack", "project_open", "eval_run")   # they write or replace the app's source


async def _workbench(ws, root: Path, pool: BuildPool, limits: Limits, counter: list, model_factory=None, warmer=None, own=None):
    import websockets
    from .agent import Agent, default_model
    if not await limits.place():
        await ws.send(json.dumps({"t": "end", "reason": "busy", "error": "all sessions are in use; try again later"}))
        return
    counter[0] += 1
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    put = lambda m: loop.call_soon_threadsafe(outbox.put_nowait, m)
    bench = Bench(root / f"bench-{os.getpid()}-{counter[0]}", pool, put, own)   # two servers on one computer never share a folder
    bench.timing = "warn"   # a part that is used too early works and says so; the page's switch makes it strict (T-061)
    agent = Agent(bench, (model_factory or default_model)(), put)

    async def pump():
        while True:
            m = await outbox.get()
            await ws.send(json.dumps(m, separators=(",", ":")))

    async def build_run(m):
        try:
            res = await bench.run_own(m.get("parts"), m.get("watch"), m.get("inputs"), m.get("net")) if own else await bench.build_run(m.get("board"), m.get("files") or {}, m.get("parts"), m.get("watch"), m.get("inputs"), bool(m.get("exact")))
            if not res.get("ok") and res.get("error"):
                put({"t": "error", "error": res["error"]})
        except Exception as ex:   # files refused, parts that fail the scenario checks
            put({"t": "error", "error": str(ex)})

    async def offer_update(m):
        try:
            res = await bench.offer_update(m.get("files") or {}, m.get("parts"), m.get("path") or "/fw.bin", m.get("interrupt") or "none")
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
        from .agent import available_models, make_model
        put(dict(catalog(), assistant=agent.model is not None, assistant_models=available_models(),
                 assistant_model=getattr(agent.model, "id", None), **({"own": own.about()} if own else {})))
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                put({"t": "error", "error": "bad message: not JSON"})
                continue
            if own and m.get("t") in OF_THE_WORKBENCH:
                put({"t": "error", "error": f"{m['t']}: this server shows your own project; start `simora app` without --project for the workbench's"})
            elif m.get("t") == "build_run":
                spawn(build_run(m))
            elif m.get("t") == "offer_update":
                spawn(offer_update(m))
            elif m.get("t") == "wire":
                if warmer and m.get("board") in BOARDS:
                    warmer.want(m["board"])
                try:
                    put(dict(resolve_parts(m.get("board"), m.get("parts") or [], own=own.now["buses"] if own else None), t="wiring", board=m.get("board")))
                except (ValueError, KeyError) as ex:
                    put({"t": "error", "error": f"wiring: {ex}"})
            elif m.get("t") == "bom":   # parts and wiring list (S3-09b) for the page's Save buttons
                try:
                    from . import bom
                    b = bom.bill(m.get("board"), m.get("parts") or [], own.now["buses"] if own else None)
                    put({"t": "bom", "board": m.get("board"), "markdown": bom.markdown(b), "bom_csv": bom.items_csv(b),
                         "wiring_csv": bom.wires_csv(b), "items": len(b["items"]), "wires": len(b["wires"])})
                except (ValueError, KeyError) as ex:
                    put({"t": "error", "error": f"parts list: {ex}"})
            elif m.get("t") in ("project_pack", "project_open"):   # simora/projectzip.py
                try:
                    if m["t"] == "project_pack":
                        data = projectzip.pack(str(m.get("board")), dict(m.get("files") or {}), list(m.get("parts") or []), m.get("inputs") or [], m.get("timing"))
                        put({"t": "project_zip", "name": f"simora-{m['board']}.zip", "data": base64.b64encode(data).decode()})
                    else:
                        put(dict(projectzip.unpack(base64.b64decode(str(m.get("data", "")))), t="project", opened=True))
                except (ValueError, KeyError, TypeError, EngineError) as ex:
                    put({"t": "error", "about": "project", "error": f"project: {ex}"})
            elif m.get("t") == "timing":
                try:
                    bench.set_timing(m.get("mode"))
                except ValueError as ex:
                    put({"t": "error", "error": str(ex)})
            elif m.get("t") == "model":   # the page's model picker: only ids with a key on this server
                chosen = make_model(str(m.get("id", "")))
                if chosen:
                    agent.model = chosen
                    put({"t": "model", "id": chosen.id})
                else:
                    put({"t": "error", "error": f"model {m.get('id')!r} is not available on this server"})
            elif m.get("t") == "evals_get":
                put(_evals_state(root))
            elif m.get("t") == "eval_run":
                spawn(_eval_run(m, root, pool, put))
            elif m.get("t") == "chat":
                put({"t": "chat", "role": "user", "text": str(m.get("text", ""))[:4000]})
                spawn(agent.ask(str(m.get("text", ""))[:4000]))
            elif bench.sess:
                _handle_client_message(bench.sess, raw)
            else:
                put({"t": "error", "error": "no session running: build_run first"})
    except websockets.ConnectionClosed:   # the browser went away
        pass
    except Exception as e:   # a server bug: logged and told to the page, not swallowed
        import traceback
        traceback.print_exc()
        try:
            await ws.send(json.dumps({"t": "end", "reason": "error", "error": f"server error: {type(e).__name__}: {e}"}))
        except Exception:
            pass
    finally:
        limits.closing += 1
        try:
            for t in list(tasks):
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await bench.stop_session()
            await asyncio.sleep(0.2)
            sender.cancel()
        finally:
            limits.active, limits.closing = limits.active - 1, limits.closing - 1


def _eval_root(root: Path) -> Path:
    import os
    return Path(os.environ.get("SIMORA_EVAL_DIR") or root.parent / "evals")


def _evals_state(root: Path) -> dict:
    """The page's Evaluations view: the newest results, the tasks, and the models this server can run."""
    from .agent import available_models
    from .evals import load_tasks
    runs = sorted(_eval_root(root).glob("*/results.json"), key=lambda p: p.stat().st_mtime)
    doc = json.loads(runs[-1].read_text()) if runs else None
    return {"t": "evals", "doc": doc, "runs": [p.parent.name for p in runs][-20:], "models": available_models(),
            "tasks": [{"id": x["id"], "title": x["title"], "board": x["board"]} for x in load_tasks()]}


EVAL_LOCK = asyncio.Lock()   # one evaluation at a time on a server: each run builds and simulates


async def _eval_run(m: dict, root: Path, pool, put):
    """Runs the chosen models on the chosen tasks (the user's keys are on this server; the page sends ids)."""
    from .agent import make_model
    from .evals import load_tasks, run_all
    if EVAL_LOCK.locked():
        put({"t": "eval_progress", "text": "an evaluation is already running on this server", "done": True})
        return
    async with EVAL_LOCK:
        models = [x for x in (make_model(str(i)) for i in (m.get("models") or [])) if x]
        tasks = load_tasks([str(i) for i in (m.get("tasks") or [])] or None)
        if not models or not tasks:
            put({"t": "eval_progress", "text": "choose at least one available model and one task", "done": True})
            return
        out = _eval_root(root) / time.strftime("%Y%m%d-%H%M%S")
        try:
            limit = m.get("max_cost")
            limit = min(float(limit), 50.0) if isinstance(limit, (int, float)) and limit > 0 else 3.0
            await run_all(models, tasks, out, pool, say=lambda s: put({"t": "eval_progress", "text": s}), max_cost=limit)
        except Exception as ex:
            put({"t": "eval_progress", "text": f"evaluation stopped: {ex}", "done": True})
        put(dict(_evals_state(root)))
        put({"t": "eval_progress", "text": f"results in {out}", "done": True})


def _page(connection, request):
    from websockets.datastructures import Headers
    from websockets.http11 import Response
    if (origin := request.headers.get("Origin")) and origin.split("://")[-1] != request.headers.get("Host"):
        return Response(403, "Forbidden", Headers([("Content-Length", "0")]), b"")   # another site's page in the same browser: no builds and runs for it
    if request.headers.get("Upgrade", "").lower() == "websocket":
        return None
    if request.path.split("?")[0] not in ("/", "/index.html"):
        return Response(404, "Not Found", Headers([("Content-Length", "0")]), b"")
    body = page().replace("<body>", '<body data-served="1" data-bench="1">', 1).encode()
    return Response(200, "OK", Headers([("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
                                        ("Cache-Control", "no-store")]), body)


def _runs(pid: str) -> bool:
    try:
        os.kill(int(pid), 0)
    except (ProcessLookupError, ValueError, OverflowError):
        return False
    except PermissionError:   # another user's
        pass
    return True


def clear_old(root: Path):
    """Removes the work folders of servers that no longer run."""
    for d in root.glob("bench-*"):
        pid = d.name.split("-")[1]
        if d.name.count("-") == 1 or not _runs(pid):   # bench-<n>: from before the server's id was in it
            shutil.rmtree(d, ignore_errors=True)


class Warmer:
    """Builds the starter project of the board that the page shows while the user still reads and edits: the framework and the libraries are
    then compiled when they press Build & run. One board at a time, the newest one next, after it has stayed for `settle` seconds."""

    def __init__(self, pool: BuildPool, build=None, settle: float = 3.0):
        from .build import warm
        self.build = build or (lambda board: warm([board], pool=pool, say=lambda s: None))
        self.settle, self.board, self.done, self.cond = settle, None, set(), threading.Condition()
        threading.Thread(target=self._run, daemon=True).start()

    def want(self, board: str) -> None:
        with self.cond:
            if board != self.board:
                self.board = board
                self.cond.notify()

    def _run(self):
        while True:
            with self.cond:
                self.cond.wait_for(lambda: self.board and self.board not in self.done)
                board = self.board
                if self.cond.wait_for(lambda: self.board != board, self.settle):
                    continue   # another board meanwhile
            self.done.add(board)
            self.build(board)


def run_app(port: int = 8765, limits: Limits | None = None, root: Path | None = None, slots: int = 2, warm: bool = False, own=None):
    import websockets
    from .engines import renode
    root = root or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "bench"
    root.mkdir(parents=True, exist_ok=True)
    clear_old(root)
    pool, limits, counter = BuildPool(slots=slots), limits or Limits(), [0]
    if os.environ.get("SIMORA_POOL", "1") != "0":
        renode.POOL = renode.RenodePool(renode.default_exe(), size=1)

    warmer = None
    if warm:   # nobody has run this build of the libraries yet: the first visitor should not wait for them
        warmer = Warmer(pool)
        warmer.want(next(iter(BOARDS)))

    async def main():
        async with websockets.serve(lambda ws: _workbench(ws, root, pool, limits, counter, warmer=warmer, own=own), "127.0.0.1", port,
                                    process_request=_page, max_size=4 * 1024 * 1024):
            if own:
                print(f"{own.p['kind']} project {own.p['root'].name}: {own.p['what']}")
            print(f"Simora workbench: open http://127.0.0.1:{port}/", flush=True)
            await asyncio.Future()

    asyncio.run(main())
