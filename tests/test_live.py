"""Live session helpers (S3-02): PWM summary, display packing, client messages."""
import json

import pytest

from simora.live import pack_rows, pwm_of, unpack_rows
from simora.serve import _handle_client_message


def test_pwm_of_square_wave():
    edges = []
    for k in range(5):   # 1 kHz, 25 % duty
        t = k * 1e-3
        edges += [(1, t), (0, t + 0.25e-3)]
    assert pwm_of(edges) == (25.0, 1000.0)


def test_pwm_of_needs_a_full_period():
    assert pwm_of([(1, 0.0), (0, 0.001)]) is None


def test_pack_rows_round_trip_odd_width():
    rows = [[(x * y + x) % 3 == 0 for x in range(13)] for y in range(5)]
    rows = [[1 if v else 0 for v in r] for r in rows]
    assert unpack_rows(pack_rows(rows), 13, 5) == rows


class FakeSession:
    def __init__(self):
        self.calls = []

    def set(self, *a): self.calls.append(("set",) + a)
    def drive(self, *a): self.calls.append(("drive",) + a)
    def analog(self, *a): self.calls.append(("analog",) + a)
    def stop(self): self.calls.append(("stop",))
    def pause(self): self.calls.append(("pause",))
    def resume(self): self.calls.append(("resume",))
    def emit(self, m): self.calls.append(("emit", m["t"]))


def test_client_messages():
    s = FakeSession()
    for m in ({"t": "set", "part": "sht", "input": "temperature_c", "value": 30},
              {"t": "drive", "pin": "PA0", "level": 1}, {"t": "analog", "pin": "PA1", "volts": 1.2},
              {"t": "pause"}, {"t": "resume"}, {"t": "stop"}, {"t": "fly"}, {"t": "set", "part": "sht"}):
        _handle_client_message(s, json.dumps(m))
    _handle_client_message(s, "not json")
    assert s.calls == [("set", "sht", "temperature_c", 30), ("drive", "PA0", 1), ("analog", "PA1", 1.2),
                       ("pause",), ("resume",), ("stop",), ("emit", "error"), ("emit", "error"), ("emit", "error")]


def test_is_ws2812_tells_led_data_from_pwm():
    from simora.live import is_ws2812
    led, t = [], 0.0
    for bit in [1, 0, 1, 1, 0, 0, 1, 0, 1, 1]:
        hi = 0.9e-6 if bit else 0.35e-6
        led += [(1, t), (0, t + hi)]
        t += 1.25e-6
    pwm = []
    for k in range(10):
        pwm += [(1, k * 1e-3), (0, k * 1e-3 + 0.5e-3)]
    assert is_ws2812(led) and not is_ws2812(pwm)


def test_server_serves_the_page_on_plain_get():
    from websockets.datastructures import Headers
    from websockets.http11 import Request
    from simora.serve import _page
    r = _page(None, Request("/", Headers([("Host", "x")])))
    assert r.status_code == 200 and b'data-served="1"' in r.body and b"Simora" in r.body
    assert _page(None, Request("/", Headers([("Upgrade", "websocket")]))) is None
    assert _page(None, Request("/nope", Headers())).status_code == 404


def test_ble_messages_and_actions():
    from simora.live import LiveSession
    s = FakeSession()
    s.ble = lambda *a: s.calls.append(("ble",) + a)
    _handle_client_message(s, json.dumps({"t": "ble", "action": "write", "data": "hi\n"}))
    _handle_client_message(s, json.dumps({"t": "ble"}))   # no action: refused
    assert s.calls == [("ble", "write", "hi\n"), ("emit", "error")]
    with pytest.raises(ValueError):   # the session takes only connect, disconnect, write
        LiveSession.ble(object.__new__(LiveSession), "pair")


def test_http_requests_are_checked():
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    for bad in (("FETCH", "/x"), ("GET", "status")):
        with pytest.raises(ValueError):
            LiveSession.http(s, *bad)


def test_http_stub_answers_are_checked():
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    for bad in (("FETCH", "/x", 200), ("GET", "x", 200), ("GET", "/x", 99)):
        with pytest.raises(ValueError):
            LiveSession.http_route(s, *bad)
    f = FakeSession()
    f.http_route = lambda *a: f.calls.append(("http_route",) + a)
    _handle_client_message(f, json.dumps({"t": "http_route", "path": "/api/led", "body": "on"}))
    assert f.calls == [("http_route", "GET", "/api/led", 200, "on")]


def test_which_sessions_can_hibernate():
    from simora.runner import Run
    r = object.__new__(Run)
    r.engine, r.services = type("E", (), {"hibernate": lambda self, p: None})(), {"mqtt": object()}
    assert Run.can_hibernate(r)
    r.services = {"can": object()}   # twin: the CAN bridge's socket accepts once
    assert not Run.can_hibernate(r)
    r.engine, r.services = object(), {}   # QEMU: no snapshot support here
    assert not Run.can_hibernate(r)


def test_renode_bridges_keep_their_sockets_out_of_snapshots():
    # Renode's Save fails on a socket or a stream; the bridges mark them [Transient] and connect again
    from pathlib import Path
    eng = Path(__file__).resolve().parents[1] / "simora" / "engines"
    for name in ("SocketI2C.cs", "SocketSPI.cs", "GpioWatch.cs", "PinParts.cs"):
        text = (eng / name).read_text()
        for field in ("TcpClient", "StreamReader", "StreamWriter"):
            for line in text.splitlines():
                if line.strip().startswith("private") and f" {field} " in line:
                    i = text.splitlines().index(line)
                    assert text.splitlines()[i - 1].strip() == "[Transient]", (name, line)
