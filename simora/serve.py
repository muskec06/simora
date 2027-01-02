# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""WebSocket server for live sessions (S3-02, first slice).

`python -m simora serve <session.yaml> [--port 8765]` listens on 127.0.0.1 only. Each connection starts a
fresh session of that file; messages are those of docs/live-protocol.md, one JSON object per text frame.
The firmware and parts come from the file on the server, never from the client. Needs the `websockets`
package (BSD licence): pip install websockets.
"""
import asyncio
import json
import re
import os
import threading
from pathlib import Path

from .live import LiveSession


def _handle_client_message(sess: LiveSession, raw: str):
    try:
        m = json.loads(raw)
        t = m.get("t")
        if t == "set":
            sess.set(m["part"], m["input"], m["value"])
        elif t == "fault":
            sess.fault(m["part"], m["mode"])
        elif t == "drive":
            sess.drive(m["pin"], m["level"])
        elif t == "analog":
            sess.analog(m["pin"], m["volts"])
        elif t == "supply":
            sess.supply(m["volts"])
        elif t == "timing":
            sess.timing(m["mode"])
        elif t == "usb":
            sess.usb(m["state"])
        elif t == "signal":
            sess.feed(m.get("part"), m["signal"], m.get("input"), m.get("pin"))
        elif t == "part":
            sess.part(m["name"], m["value"], m.get("input"))
        elif t == "mqtt":
            sess.mqtt(m["topic"], m["payload"])
        elif t == "http":
            sess.http(m.get("method", "GET"), m["path"], m.get("body", ""))
        elif t == "http_route":
            sess.http_route(m.get("method", "GET"), m["path"], m.get("status", 200), m.get("body", ""))
        elif t == "ble":
            sess.ble(m["action"], m.get("data", ""))
        elif t == "can":
            sess.can(m["frame"])
        elif t == "modem":
            sess.modem(**{k: m[k] for k in ("network", "sim", "csq", "drop_flows") if k in m})
        elif t == "modbus":
            sess.modbus(m["device"], m["table"], m["start"], m["values"])
        elif t == "gps":
            sess.gps(**{k: m[k] for k in ("lat", "lon", "alt", "sats") if k in m})
        elif t == "capture":
            sess.capture(m["seconds"], m.get("pins"))
        elif t == "probe":
            sess.probe(m["pin"], m.get("on", True))
        elif t == "power":
            sess.power()
        elif t == "stress":
            sess.stress(m.get("window", 4.0))
        elif t == "battery":
            sess.battery()
        elif t == "stop":
            sess.stop()
        elif t == "pause":
            sess.pause()
        elif t == "resume":
            sess.resume()
        else:
            raise ValueError(f"unknown message type {t!r}")
    except (ValueError, KeyError, TypeError) as ex:
        sess.emit({"t": "error", "error": f"bad message: {ex}"})


class Limits:
    """How many sessions run at once and for how long (S3-02). A paused session holds its engine until
    hibernate_s; then (Renode boards) its engine goes to disk, it no longer counts as active, and it may stay
    hibernated for hibernated_s. max_wall_s counts the time a session holds an engine."""
    def __init__(self, max_sessions: int = 4, max_wall_s: float = 1800.0, paused_s: float = 300.0,
                 hibernate_s: float | None = 30.0, hibernated_s: float = 86400.0):
        self.max_sessions, self.max_wall_s, self.paused_s = max_sessions, max_wall_s, paused_s
        self.hibernate_s, self.hibernated_s = hibernate_s, hibernated_s
        self.active = self.closing = 0   # closing: of the active ones, those whose page has gone and whose engine is still stopping

    async def place(self) -> bool:
        """Takes a place for a new page. When all are taken, it waits for one that is being given back (a reload, a page closed a moment ago: Renode may
        need 10 s to end); False when every place is really in use."""
        until = asyncio.get_running_loop().time() + 60
        while self.active >= self.max_sessions:
            if not self.closing or asyncio.get_running_loop().time() > until:
                return False
            await asyncio.sleep(0.1)
        self.active += 1
        return True


async def _session(ws, spec: Path, out_root: Path, watch, counter, limits: Limits):
    if not await limits.place():
        await ws.send(json.dumps({"t": "end", "reason": "busy", "error":
                                  f"all {limits.max_sessions} sessions are in use; try again later"}))
        return
    try:
        await _run_session(ws, spec, out_root, watch, counter, limits)
    finally:
        limits.active -= 1


SNAPSHOTS = {"tick", "display", "tft", "lcd"}   # whole pictures: a later one makes an earlier one useless
BACKLOG = 64   # messages waiting for a slow browser before superseded snapshots are dropped


def squash(msgs: list) -> list:
    """Keep every message but the snapshots a later one of the same kind (and part) replaces, in order.
    A browser that reads slowly (a busy or background tab) then catches up on the newest screen
    instead of replaying a queue of old ones and lagging further behind."""
    last = {}
    for i, m in enumerate(msgs):
        if m.get("t") in SNAPSHOTS:
            last[(m["t"], m.get("part"))] = i
    return [m for i, m in enumerate(msgs) if m.get("t") not in SNAPSHOTS or last[(m["t"], m.get("part"))] == i]


async def _run_session(ws, spec: Path, out_root: Path, watch, counter, limits: Limits):
    counter[0] += 1
    out = out_root / f"session-{counter[0]}"
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    sess = LiveSession(spec, out, watch=watch)
    sess.hibernate_s = limits.hibernate_s
    sess.listeners.append(lambda msg: loop.call_soon_threadsafe(outbox.put_nowait, msg))
    th = threading.Thread(target=sess.run_forever, daemon=True)
    th.start()

    async def pump():
        batch: list = []
        while True:
            if not batch:
                batch.append(await outbox.get())
            if outbox.qsize() > BACKLOG:   # the browser fell behind: drop what it no longer needs
                while not outbox.empty():
                    batch.append(outbox.get_nowait())
                batch = squash(batch)
            msg = batch.pop(0)
            await ws.send(json.dumps(msg, separators=(",", ":")))
            if msg["t"] == "end":
                return

    state = {"asleep": False}   # hibernated and not counted in limits.active

    async def guard():   # ends a session that ran too long, or stayed paused (or hibernated) too long
        held, paused_since, asleep_since, last = 0.0, None, None, loop.time()
        while th.is_alive():
            await asyncio.sleep(1)
            now = loop.time()
            if sess.hibernated:   # no engine: not active, not on the wall clock
                if asleep_since is None:
                    asleep_since, state["asleep"] = now, True
                    limits.active -= 1
            elif asleep_since is not None:
                asleep_since, state["asleep"] = None, False
                limits.active += 1
            else:
                held += now - last
            last = now
            paused_since = None if sess.running.is_set() or sess.hibernated else (paused_since or now)
            if held > limits.max_wall_s or (paused_since and now - paused_since > limits.paused_s) \
                    or (asleep_since and now - asleep_since > limits.hibernated_s):
                sess.emit({"t": "error", "error": "session time limit reached"})
                sess.stop()
                return

    sender = asyncio.create_task(pump())
    watchdog = asyncio.create_task(guard())
    try:
        async for raw in ws:
            _handle_client_message(sess, raw)
    except Exception:   # the browser went away: end the session
        pass
    finally:
        sess.stop()
        limits.closing += 1
        try:
            await asyncio.to_thread(th.join, 30)
        finally:
            limits.closing -= 1
        watchdog.cancel()
        if state["asleep"]:   # _session gives back one slot; a hibernated session had given it already
            limits.active += 1
        try:
            await asyncio.wait_for(sender, 5)
        except Exception:
            sender.cancel()


WEB = Path(__file__).parent / "web" / "index.html"


def page() -> str:
    """The page as one file: each `@@include page/<file>` line of index.html replaced by that file's text."""
    return re.sub(r"(?m)^@@include (\S+)\n", lambda m: (WEB.parent / m[1]).read_text(), WEB.read_text())


def _page(connection, request):
    """Plain HTTP GET (no WebSocket upgrade): the live board page, which then connects back here."""
    if request.headers.get("Upgrade", "").lower() == "websocket":
        return None
    from websockets.datastructures import Headers
    from websockets.http11 import Response
    if request.path.split("?")[0] not in ("/", "/index.html"):
        return Response(404, "Not Found", Headers([("Content-Length", "0")]), b"")
    body = page().replace("<body>", '<body data-served="1">', 1).encode()
    return Response(200, "OK", Headers([("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
                                        ("Cache-Control", "no-store")]), body)


def serve(spec: Path, port: int = 8765, watch=(), out_root: Path | None = None, limits: Limits | None = None):
    import websockets
    spec = spec.resolve()
    out_root = out_root or spec.parent / ".simora" / f"live-{spec.stem}"
    counter = [0]
    limits = limits or Limits()
    from .check import check
    from .engines import renode
    _, board, _ = check(spec)
    if board.get("engine", "renode") == "renode" and os.environ.get("SIMORA_POOL", "1") != "0":
        renode.POOL = renode.RenodePool(renode.default_exe(), size=1)   # warm Renode: no wait for its start

    async def main():
        async with websockets.serve(lambda ws: _session(ws, spec, out_root, watch, counter, limits),
                                    "127.0.0.1", port, process_request=_page):
            print(f"live sessions of {spec.name}: open http://127.0.0.1:{port}/ (WebSocket on the same port)", flush=True)
            await asyncio.Future()

    asyncio.run(main())
