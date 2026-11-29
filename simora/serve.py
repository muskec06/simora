"""WebSocket server for live sessions (S3-02, first slice).

`python -m simora serve <session.yaml> [--port 8765]` listens on 127.0.0.1 only. Each connection starts a
fresh session of that file; messages are those of docs/live-protocol.md, one JSON object per text frame.
The firmware and parts come from the file on the server, never from the client. Needs the `websockets`
package (BSD licence): pip install websockets.
"""
import asyncio
import json
import threading
from pathlib import Path

from .live import LiveSession


def _handle_client_message(sess: LiveSession, raw: str):
    try:
        m = json.loads(raw)
        t = m.get("t")
        if t == "set":
            sess.set(m["part"], m["input"], m["value"])
        elif t == "drive":
            sess.drive(m["pin"], m["level"])
        elif t == "analog":
            sess.analog(m["pin"], m["volts"])
        elif t == "stop":
            sess.stop()
        else:
            raise ValueError(f"unknown message type {t!r}")
    except (ValueError, KeyError, TypeError) as ex:
        sess.emit({"t": "error", "error": f"bad message: {ex}"})


async def _session(ws, spec: Path, out_root: Path, watch, counter):
    counter[0] += 1
    out = out_root / f"session-{counter[0]}"
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    sess = LiveSession(spec, out, watch=watch)
    sess.listeners.append(lambda msg: loop.call_soon_threadsafe(outbox.put_nowait, msg))
    th = threading.Thread(target=sess.run_forever, daemon=True)
    th.start()

    async def pump():
        while True:
            msg = await outbox.get()
            await ws.send(json.dumps(msg, separators=(",", ":")))
            if msg["t"] == "end":
                return

    sender = asyncio.create_task(pump())
    try:
        async for raw in ws:
            _handle_client_message(sess, raw)
    except Exception:   # the browser went away: end the session
        pass
    finally:
        sess.stop()
        await asyncio.to_thread(th.join, 30)
        try:
            await asyncio.wait_for(sender, 5)
        except Exception:
            sender.cancel()


def serve(spec: Path, port: int = 8765, watch=(), out_root: Path | None = None):
    import websockets
    spec = spec.resolve()
    out_root = out_root or spec.parent / ".simora" / f"live-{spec.stem}"
    counter = [0]

    async def main():
        async with websockets.serve(lambda ws: _session(ws, spec, out_root, watch, counter), "127.0.0.1", port):
            print(f"live sessions of {spec.name} on ws://127.0.0.1:{port}", flush=True)
            await asyncio.Future()

    asyncio.run(main())
