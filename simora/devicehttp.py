# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Requests from the host to a server on the device: HTTP and WebSocket (a part of runner.Run)."""
import re
import socket
import threading

from .runtext import _describe
from .runutil import QUANTUM, seconds

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _ws_frame(opcode: int, payload: bytes) -> bytes:
    """A client frame (FIN, masked, RFC 6455 5.2)."""
    import os
    import struct
    key = os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n))
    return head + key + bytes(b ^ key[i & 3] for i, b in enumerate(payload))


def _ws_read(c, stop) -> tuple[int, bytes] | None:
    """One server frame (opcode, payload), None when the connection closed or stop was set."""
    import struct

    def take(n):
        buf = b""
        while len(buf) < n:
            if stop.is_set():
                return None
            try:
                chunk = c.recv(n - len(buf))
            except socket.timeout:
                continue
            if not chunk:
                return None
            buf += chunk
        return buf
    h = take(2)
    if h is None:
        return None
    n = h[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", take(2) or b"\0\0")[0]
    elif n == 127:
        n = struct.unpack(">Q", take(8) or b"\0" * 8)[0]
    mask = take(4) if h[1] & 0x80 else None
    data = take(n) if n else b""
    if data is None:
        return None
    if mask:
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
    return h[0] & 0x0F, data


def _ws_session(c, path: str, sends: list, want, messages: list, stop) -> dict:
    """The handshake, the sends, the reads: what the step needs to judge."""
    import base64
    import hashlib
    import os
    key = base64.b64encode(os.urandom(16)).decode()
    c.sendall((f"GET {path} HTTP/1.1\r\nHost: device\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    c.settimeout(0.2)
    head = b""
    while b"\r\n\r\n" not in head and not stop.is_set():
        try:
            chunk = c.recv(1)
        except socket.timeout:
            continue
        if not chunk:
            break
        head += chunk
    text = head.decode("latin-1")
    status = int(text.split(" ", 2)[1]) if text.startswith("HTTP/") else None
    out = {"status": status, "head": text}
    if status != 101:
        return out
    m = re.search(r"(?im)^sec-websocket-accept:\s*(\S+)", text)
    expect = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    out["accept_ok"] = bool(m) and m.group(1) == expect
    for s in sends:
        c.sendall(_ws_frame(0x1, s.encode()))
    while want and not stop.is_set():
        f = _ws_read(c, stop)
        if f is None:
            break
        op, data = f
        if op == 0x8:
            break
        if op == 0x1:
            msg = data.decode("utf-8", "replace")
            messages.append(msg)
            if want.search(msg):
                out["matched"] = msg
                break
    try:
        c.sendall(_ws_frame(0x8, b"\x03\xe8"))   # 1000, normal closure
    except OSError:
        pass
    return out


def _http_parts(raw: bytes) -> tuple:
    """Head, body text and Content-Encoding of a response; a gzip body is decompressed, as a browser does."""
    import gzip
    head, _, body = raw.partition(b"\r\n\r\n")
    head = head.decode("latin-1")
    m = re.search(r"(?im)^content-encoding:\s*(\S+)\s*$", head)
    encoding = m.group(1).lower() if m else ""
    if encoding == "gzip":
        try:
            body = gzip.decompress(body)
        except (OSError, EOFError) as ex:
            return head, f"<gzip body that does not decompress: {ex}>", encoding
    return head, body.decode("utf-8", "replace"), encoding


def _http_complete(data: bytes) -> bool:
    """A whole HTTP response: the head and Content-Length bytes of body (without Content-Length: never, the
    server ends it by closing)."""
    head, sep, body = data.partition(b"\r\n\r\n")
    if not sep:
        return False
    m = re.search(rb"(?im)^content-length:\s*(\d+)\s*$", head)
    return bool(m) and len(body) >= int(m.group(1))


class DeviceRequests:
    def _request(self, q: dict, st: dict) -> dict:
        """HTTP request from the host to a server on the device. The call runs in a thread so virtual time keeps
        advancing while the guest answers; connection errors are retried (the server may not listen yet)."""
        host_port = self.served[q["port"]]
        box = {}
        stop = threading.Event()
        method, path, body = q.get("method", "GET"), q["path"], q.get("body", "")
        accept = "Accept-Encoding: gzip\r\n" if q.get("gzip", True) else ""   # as a browser asks

        def go():
            while not stop.is_set():
                try:
                    with socket.create_connection(("127.0.0.1", host_port), timeout=3) as c:
                        c.sendall((f"{method} {path} HTTP/1.0\r\nHost: device\r\n{accept}Content-Length: {len(body)}\r\n\r\n"
                                   + body).encode())
                        data = b""
                        while not _http_complete(data) and (chunk := c.recv(4096)):
                            data += chunk   # a server that keeps the connection open (esp_http_server) ends at
                                            # Content-Length, one that closes it at the close
                    if data:
                        box["raw"] = data
                        return
                except OSError:
                    pass
                stop.wait(0.2)

        start, within = self.vt, seconds(q.get("within", "5s"))
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive() and self.vt - start < within - 1e-9 and self.vt < self.timeout - 1e-9:
            self.advance(QUANTUM)
        stop.set()
        th.join(1)
        out = {"step": _describe(st), "at_s": round(self.vt, 3)}
        raw = box.get("raw")
        if raw is None:
            return {**out, "result": "fail", "hint": f"no answer from the device on port {q['port']} within "
                    f"{within:g} s (is the server listening, and the port in board.serve?)"}
        head, text, encoding = _http_parts(raw)
        status = int(head.split(" ", 2)[1]) if head.startswith("HTTP/") else 0
        self.replies = getattr(self, "replies", []) + [{"port": q["port"], "path": path, "status": status, "body": text[:200],
                                                         **({"encoding": encoding} if encoding else {})}]
        want = q.get("status")
        if (status != want) if want else not 200 <= status < 300:
            return {**out, "result": "fail", "hint": f"status {status}, expected {want or '2xx'}; body: {text[:80]!r}"}
        if "reply" in q and not re.search(q["reply"], text):
            return {**out, "result": "fail", "hint": f"reply /{q['reply']}/ not in the body: {text[:120]!r}"}
        return {**out, "result": "pass"}

    def _ws_request(self, q: dict, st: dict) -> dict:
        """A WebSocket from the host to the device: the upgrade (its accept key checked), the `send` messages
        as masked text frames, then messages read until one matches `reply`; closed with a close frame. Runs in
        a thread like _request, so virtual time keeps advancing while the device answers."""
        host_port = self.served[q["port"]]
        sends = q.get("send", [])
        sends = [sends] if isinstance(sends, str) else list(sends)
        want = re.compile(q["reply"]) if "reply" in q else None
        box = {"messages": []}
        stop = threading.Event()

        def go():
            while not stop.is_set():
                try:
                    with socket.create_connection(("127.0.0.1", host_port), timeout=3) as c:
                        box.update(_ws_session(c, q["path"], sends, want, box["messages"], stop))
                    return
                except OSError as e:
                    box["error"] = str(e)
                stop.wait(0.2)

        start, within = self.vt, seconds(q.get("within", "5s"))
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive() and self.vt - start < within - 1e-9 and self.vt < self.timeout - 1e-9:
            self.advance(QUANTUM)
        stop.set()
        th.join(1)
        out = {"step": _describe(st), "at_s": round(self.vt, 3)}
        status, got = box.get("status"), box["messages"]
        self.replies = getattr(self, "replies", []) + [{"port": q["port"], "path": q["path"], "status": status,
                                                         "ws": got[-5:]}]
        if status is None:
            return {**out, "result": "fail", "hint": f"no WebSocket answer on port {q['port']} within {within:g} s"
                    + (f" ({box['error']})" if box.get("error") else "")}
        if "status" in q:
            return {**out, "result": "pass" if status == q["status"] else "fail",
                    **({} if status == q["status"] else {"hint": f"upgrade status {status}, expected {q['status']}"})}
        if status != 101:
            return {**out, "result": "fail", "hint": f"upgrade status {status}, expected 101: {box.get('head', '')[:80]!r}"}
        if not box.get("accept_ok"):
            return {**out, "result": "fail", "hint": "Sec-WebSocket-Accept does not match the key (RFC 6455 4.2.2)"}
        if want and not box.get("matched"):
            return {**out, "result": "fail", "hint": f"no message matched /{q['reply']}/; last: {got[-3:]!r}"}
        return {**out, "result": "pass", "line": box.get("matched", "")}
