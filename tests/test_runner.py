# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Runner logic without an engine: durations, step names, expectations and hints."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import runner  # noqa: E402
from simora.engines.renode import ANSI, PROMPT  # noqa: E402


def test_seconds():
    assert runner.seconds("2s") == 2.0 and runner.seconds("500ms") == 0.5 and runner.seconds(3) == 3.0
    with pytest.raises(ValueError):
        runner.seconds("two seconds")


def test_describe():
    assert runner._describe({"expect": {"uart": "T=1", "within": "1s"}}) == "uart /T=1/ within 1s"
    assert runner._describe({"expect": {"uart": "boot", "absent": True, "within": "3s"}}) == "no uart /boot/ for 3s"
    assert runner._describe({"expect": {"i2c": {"device": "bme280", "write": [0xF4, 0x27]}}}) == "i2c bme280 write F4 27"
    assert runner._describe({"set": {"bme280": {"temperature_c": 30}}}) == "set bme280.temperature_c=30"


class FakeServer:
    address = 0x76
    trace = [(0.6, "W 76 F2 01"), (0.6, "W 76 F4 27"), (1.0, "R 76 F7 > 65")]


def fake_run(uart):
    r = runner.Run.__new__(runner.Run)
    r.uart, r.parts, r.board = uart, {"bme280": FakeServer()}, {"uart": "usart1"}
    return r


def test_uart_expectation_only_looks_after_the_mark():
    r = fake_run([(0.5, "T=25.08"), (1.0, "T=31.50")])
    assert r._expect({"uart": r"T=25\.08"}, 0, 0) == (True, {"at_s": 0.5, "line": "T=25.08"})
    assert r._expect({"uart": r"T=25\.08"}, 1, 0) == (False, None)


def test_i2c_expectation_and_hint():
    r = fake_run([])
    assert r._expect({"i2c": {"device": "bme280", "write": [0xF4, 0x27]}}, 0, 0)[0]
    assert not r._expect({"i2c": {"device": "bme280", "write": [0xF4, 0x25]}}, 0, 0)[0]
    assert r._hint({"i2c": {"device": "bme280", "write": [0xF4, 0x25]}}) == "writes seen: W 76 F2 01; W 76 F4 27"


def test_hints_for_uart():
    assert "no output on usart1" in fake_run([])._hint({"uart": "x"})
    assert "fatal error: [F] BME280 missing" in fake_run([(0.1, "[F] BME280 missing")])._hint({"uart": "x"})
    assert "last line: 'T=1'" in fake_run([(0.1, "T=1")])._hint({"uart": "x"})
    lines = [(t, f"[I] second {t} at {t}070 ms: tone {1000 if t != 10 else 998} mg, missing 0") for t in range(1, 13)]
    said = fake_run(lines)._hint({"uart": r"second 10 at (\d+) ms: tone (999|1000|1001) mg, missing 0"})
    assert "nearest line: '[I] second 10 at 10070 ms: tone 998 mg" in said and "last line: '[I] second 12" in said
    assert "nearest" not in fake_run([(0.1, "boot"), (0.2, "T=1")])._hint({"uart": "BME280 ready"})


def test_monitor_prompt_after_ansi_and_telnet_bytes():
    raw = b"\xff\xfd\x00\x1b[0mRenode, version 1.15.3\n\r\x1b[31;1m(monitor) \x1b[0m"
    text = ANSI.sub(b"", raw).decode().replace("\r", "")
    assert PROMPT.search(text) and text.startswith("Renode")
    assert PROMPT.search("x\n(simora) ")


def test_http_response_ends_at_content_length():
    from simora.runner import _http_complete
    head = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 12\r\n\r\n"
    assert _http_complete(head + b'{"led":true}')            # esp_http_server keeps the socket open: stop here
    assert not _http_complete(head + b'{"led":')             # twin: body not all there yet
    assert not _http_complete(b"HTTP/1.0 200 OK\r\n\r\nno length")   # no Content-Length: read to the close
    assert not _http_complete(b"HTTP/1.1 200 OK\r\nContent-Le")


def _ws_test_server(behaviour):
    """One connection: answers the upgrade as `behaviour` says, echoes one text message upper-cased."""
    import base64
    import hashlib
    import socket as so
    import threading
    srv = so.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        c, _ = srv.accept()
        head = b""
        while b"\r\n\r\n" not in head:
            head += c.recv(1)
        key = re.search(rb"Sec-WebSocket-Key: (\S+)", head).group(1)
        if behaviour == "busy":
            c.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n")
            return c.close()
        acc = base64.b64encode(hashlib.sha1(key + (b"x" if behaviour == "bad-key" else b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11")).digest())
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        h = c.recv(2)
        n = h[1] & 0x7F
        mask = c.recv(4)
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(c.recv(n)))
        c.sendall(bytes([0x81, 5]) + b"hello")                 # a message that does not match first
        reply = data.upper()
        c.sendall(bytes([0x81, len(reply)]) + reply)
        c.recv(16)                                             # the client's close
        c.close()
    threading.Thread(target=run, daemon=True).start()
    return srv


def test_ws_session_handshake_send_and_match():
    import socket as so
    import threading
    from simora.runner import _ws_session
    for behaviour in ("ok", "bad-key", "busy"):
        srv = _ws_test_server(behaviour)
        msgs = []
        with so.create_connection(srv.getsockname(), timeout=3) as c:
            out = _ws_session(c, "/ws", ["led:1"], re.compile("LED:1"), msgs, threading.Event())
        srv.close()
        if behaviour == "ok":
            assert out["status"] == 101 and out["accept_ok"] and out["matched"] == "LED:1" and msgs == ["hello", "LED:1"]
        elif behaviour == "bad-key":   # twin: the accept key does not belong to the request's key
            assert out["status"] == 101 and not out["accept_ok"]
        else:                          # twin: the device's slots are full
            assert out["status"] == 503 and "accept_ok" not in out


def test_http_parts_decompress_gzip_as_a_browser_does():
    import gzip
    from simora.runner import _http_parts
    page = "<title>Verino live</title>".encode()
    gz = gzip.compress(page, mtime=0)
    raw = b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\n\r\n" % len(gz) + gz
    head, text, enc = _http_parts(raw)
    assert head.startswith("HTTP/1.1 200") and text == page.decode() and enc == "gzip"
    plain = _http_parts(b"HTTP/1.1 406 Not Acceptable\r\nContent-Length: 2\r\n\r\nno")   # twin: no encoding
    assert plain[1:] == ("no", "")
    bad = _http_parts(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\n\r\nnot gzip")
    assert bad[1].startswith("<gzip body that does not decompress")


def test_every_step_that_acts_leaves_its_result():
    from types import SimpleNamespace
    r = fake_run([])
    done = []
    r.sc = {"steps": [{"supply": 2.4}, {"usb": "closed"}, {"drive": {"GPIO4": 1}}, {"analog": {"GPIO1": 1.2}}, {"modem": {"rssi": 1}}, {"gps": {"fix": False}}]}
    service = SimpleNamespace(set=lambda **kw: done.append(kw))
    r.engine = SimpleNamespace(**{k: (lambda *a, _k=k: done.append((_k, *a))) for k in ("supply", "usb", "drive", "analog")})
    r.vt = 0.0
    r.services, r._outside, r._schedule = {"modem": service, "gps": service}, {}, lambda n: {}
    got = r.steps()
    assert [(x["step"].split()[0], x["result"]) for x in got] == [(k, "done") for k in ("supply", "usb", "drive", "analog", "modem", "gps")]
    assert ("usb", "USB", "closed") in done and ("supply", "VDD", 2.4) in done
