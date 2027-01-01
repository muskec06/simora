# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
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
    def supply(self, v): self.calls.append(("supply", v))
    def usb(self, s): self.calls.append(("usb", s))
    def stop(self): self.calls.append(("stop",))
    def pause(self): self.calls.append(("pause",))
    def resume(self): self.calls.append(("resume",))
    def power(self): self.calls.append(("power",))
    def stress(self, w): self.calls.append(("stress", w))
    def emit(self, m): self.calls.append(("emit", m["t"]))


def test_client_messages():
    s = FakeSession()
    for m in ({"t": "set", "part": "sht", "input": "temperature_c", "value": 30},
              {"t": "drive", "pin": "PA0", "level": 1}, {"t": "analog", "pin": "PA1", "volts": 1.2},
              {"t": "supply", "volts": 2.4}, {"t": "usb", "state": "closed"}, {"t": "pause"}, {"t": "resume"}, {"t": "power"}, {"t": "stress"}, {"t": "stop"}, {"t": "fly"}, {"t": "set", "part": "sht"}):
        _handle_client_message(s, json.dumps(m))
    _handle_client_message(s, "not json")
    assert s.calls == [("set", "sht", "temperature_c", 30), ("drive", "PA0", 1), ("analog", "PA1", 1.2), ("supply", 2.4), ("usb", "closed"),
                       ("pause",), ("resume",), ("power",), ("stress", 4.0), ("stop",), ("emit", "error"), ("emit", "error"), ("emit", "error")]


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
    r.services = {"can": object(), "modbus": object()}   # the CAN bridge and UART links connect again
    assert Run.can_hibernate(r)
    r.engine, r.services = object(), {}   # twin: QEMU, no snapshot support here
    assert not Run.can_hibernate(r)


def test_renode_bridges_keep_their_sockets_out_of_snapshots():
    # Renode's Save fails on a socket or a stream; the bridges mark them [Transient] and connect again
    from pathlib import Path
    eng = Path(__file__).resolve().parents[1] / "simora" / "engines"
    for name in ("SocketI2C.cs", "SocketSPI.cs", "GpioWatch.cs", "PinParts.cs", "CanBridge.cs"):
        text = (eng / name).read_text()
        for field in ("TcpClient", "StreamReader", "StreamWriter", "NetworkStream"):
            for line in text.splitlines():
                if line.strip().startswith("private") and f" {field} " in line:
                    i = text.splitlines().index(line)
                    assert text.splitlines()[i - 1].strip() == "[Transient]", (name, line)


def _reconnects(port, send, expect_rx):
    import socket
    import time
    for n in range(2):   # the engine's first connection, then the one after a wake
        c = socket.create_connection(("127.0.0.1", port), timeout=5)
        c.sendall(send)
        for _ in range(100):
            if expect_rx(n + 1):
                break
            time.sleep(0.02)
        assert expect_rx(n + 1), n
        c.close()
        time.sleep(0.1)


def test_can_service_takes_the_bridge_again_after_a_wake():
    import struct
    from simora.services.can import CanBus
    bus = CanBus(lambda: 0.0)
    frame = struct.pack("<IB3x", 0x123, 1) + bytes([7]).ljust(8, b"\0")
    _reconnects(bus.port, frame, lambda k: len(bus.frames) == k)
    assert [f["id"] for f in bus.frames] == [0x123, 0x123]
    bus.close()


def test_serial_link_takes_a_new_terminal_after_a_wake():
    import socket
    from simora.services.serial import SerialLink

    class Link(SerialLink):
        got = b""

        def on_bytes(self, data):
            self.got += data
    link = Link()
    for n in range(2):   # Renode serves: the link connects, the engine ends, a new terminal after the wake
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        link.connect(srv.getsockname()[1])
        c, _ = srv.accept()
        c.sendall(b"ab")
        import time
        for _ in range(100):
            if len(link.got) == 2 * (n + 1):
                break
            time.sleep(0.02)
        c.close()
        srv.close()
        time.sleep(0.1)
    assert link.got == b"abab"   # twin: a link that kept its dead socket would refuse the second terminal
    link.close()


def test_industrial_bus_inputs_are_checked():
    import queue
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    s.inputs = queue.Queue()
    LiveSession.can(s, {"id": 0x200, "data": [42, 300]})
    LiveSession.can(s, {"id": 0x1FFFFFFF, "ext": True})
    LiveSession.modbus(s, "meter", "input", 0, [2455])
    LiveSession.gps(s, lat=39.9, lon=32.85)
    assert [s.inputs.get_nowait() for _ in range(4)] == [
        ("can", {"id": 0x200, "data": [42, 44], "ext": False, "rtr": False}),
        ("can", {"id": 0x1FFFFFFF, "data": [], "ext": True, "rtr": False}),
        ("modbus", "meter", "input", 0, [2455]), ("gps", {"lat": 39.9, "lon": 32.85})]
    for call in (lambda: LiveSession.can(s, {"id": 0x800}),            # twins: an 11-bit id too large,
                 lambda: LiveSession.modbus(s, "meter", "eeprom", 0, [1]),   # no such table,
                 lambda: LiveSession.gps(s, speed=3)):                 # no such fix field
        with pytest.raises(ValueError):
            call()
    assert s.inputs.empty()


def test_industrial_bus_messages_reach_the_session():
    from simora.serve import _handle_client_message

    def _message(s, m):
        _handle_client_message(s, json.dumps(m))
    calls = []
    sess = type("S", (), {"can": lambda self, f: calls.append(("can", f)),
                          "modbus": lambda self, *a: calls.append(("modbus", *a)),
                          "gps": lambda self, **k: calls.append(("gps", k)),
                          "emit": lambda self, m: calls.append(("emit", m))})()
    _message(sess, {"t": "can", "frame": {"id": 1}})
    _message(sess, {"t": "modbus", "device": "meter", "table": "coils", "start": 0, "values": [1]})
    _message(sess, {"t": "gps", "lat": 1, "lon": 2, "speed": 9})
    _message(sess, {"t": "modbus", "device": "meter"})   # twin: missing fields answer an error
    assert calls[:3] == [("can", {"id": 1}), ("modbus", "meter", "coils", 0, [1]), ("gps", {"lat": 1, "lon": 2})]
    assert calls[3][0] == "emit" and "bad message" in calls[3][1]["error"]


def test_an_active_low_led_is_off_until_the_firmware_drives_its_pin():
    s, _ = _capture_session(("P0.13", "P0.14", "P0.15"))
    outputs = {"P0.13"}
    s.run.engine.driven = lambda names: outputs & set(names)
    s.run.pin_level = dict.fromkeys(s.run.watch, 0)
    s._floating = {"P0.13", "P0.14", "P0.15"}
    first = [(p, 0, 0.0, None) for p in s.run.watch]            # what Renode's ports report at the start
    assert s._driven_events(s.run, first) == [("P0.13", 0, 1.0, None)]     # an output held low: lit, without an edge
    edge = ("P0.14", 1, 1.1, 0)
    assert s._driven_events(s.run, [edge]) == [edge] and s._floating == {"P0.15"}


def test_the_ports_tell_which_pins_are_driven():
    from simora.engines.renode import Renode
    e = object.__new__(Renode)
    regs = {"sysbus.gpio0 ReadDoubleWord 0x14": 1 << 13, "sysbus.gpioPortC ReadDoubleWord 0x0": 1 << 26 | 3 << 24,
            "sysbus.gpioPortC ReadDoubleWord 0x4": 2 << 20}
    e.cmd = lambda line: f"0x{regs[line]:08X}\n"
    assert e.driven(["P0.13", "P0.14", "PC13", "PC12"]) == {"P0.13", "PC13"}     # PC12 is analog
    e.family = "f1"
    assert e.driven(["PC13", "PC12"]) == {"PC13"}


def test_a_pwm_that_stops_within_a_slice_ends():
    from simora.livesignal import pwm_ended, pwm_of
    edges = [(1 - i % 2, i * 0.0005) for i in range(20)] + [(1, 0.010)]     # 1 kHz, then high for good
    p = pwm_of(edges)
    assert p == (50.0, 1000.0)
    assert not pwm_ended(edges, p[1], 0.011) and pwm_ended(edges, p[1], 0.050)


def test_a_pwm_that_stops_at_the_end_of_a_slice_ends_in_a_later_one():
    s, _ = _capture_session()
    s._pwm_open = {"PB6": ((0, 0.0995), 1000.0), "PB7": ((0, 0.099), 1000.0), "PB8": ((1, 0.09), 20.0)}
    by_pin = {"PB7": [(1, 0.1)]}
    s._silent_pwms(by_pin, 0.15)
    assert by_pin == {"PB7": [(1, 0.1)], "PB6": [(0, 0.0995)]} and list(s._pwm_open) == ["PB8"]   # 20 Hz: too early to tell


def _capture_session(watch=("PB10", "PB6")):
    import queue
    from simora.live import LiveSession
    s = object.__new__(LiveSession)
    s.inputs, s._capture, sent = queue.Queue(), None, []
    s.emit = sent.append
    s.run = type("R", (), {"vt": 1.0, "watch": list(watch), "pin_level": {"PB6": 0}, "pin_events": [],
                           "pwm_events": [], "dac_events": [], "board": {},
                           "engine": type("E", (), {"analog_events": []})()})()
    s._probes, s._probe_pn, s._probe_lv = {}, 0, {}
    return s, sent


def test_capture_carries_adc_and_dac_volts_for_the_scope():
    from simora.live import LiveSession
    s, sent = _capture_session()
    s.run.engine.analog_events += [("PA1", 1.65, 0.5), ("PA1", 3.3, 1.05), ("PA1", 0.0, 1.5)]
    s.run.dac_events += [("GPIO25", 1200, 1.02)]
    LiveSession.capture(s, 0.1)
    s._apply_inputs()
    s.run.vt = 1.1
    s._send_capture()
    m = sent[-1]
    assert m["vdd"] == 3.3 and m["analog"] == {"PA1": [[1.0, 1.65], [1.05, 3.3]]}   # value at t0, then the step
    assert m["dac"] == {"GPIO25": [[1.02, 1.2]]}


def test_probe_sends_a_meter_only_when_the_reading_changes():
    from simora.live import LiveSession
    s, sent = _capture_session()
    s.run.engine.analog_events.append(("PA1", 1.65, 0.2))
    LiveSession.probe(s, "PA1")
    s._apply_inputs()
    assert sent[-1] == {"t": "probe", "vt": 1.0, "pin": "PA1", "on": True}
    s._meters(1.0, 1.1)
    s._meters(1.1, 1.2)   # same reading: nothing new
    meters = [m for m in sent if m["t"] == "meter"]
    assert len(meters) == 1 and meters[0]["kind"] == "adc" and meters[0]["mean_v"] == 1.65
    LiveSession.probe(s, "PA1", False)
    s._apply_inputs()
    assert s._probes == {} and sent[-1]["on"] is False
    for k in range(5):   # the limit
        LiveSession.probe(s, f"PA{k}")
    errors = []
    s.emit = lambda m: errors.append(m) if m["t"] == "error" else None
    s._apply_inputs()
    assert len(s._probes) == 4 and "at most 4" in errors[0]["error"]


def test_capture_sends_every_edge_of_its_window():
    from simora.live import LiveSession
    s, sent = _capture_session()
    s.run.pin_events += [("PB6", 1, 0.9, 0)]   # before the request: not in the capture
    LiveSession.capture(s, 0.1)
    s._apply_inputs()
    assert s._capture["start"] == {"PB10": None, "PB6": 0}
    for k in range(5):   # 50 Hz, 1 ms pulses
        t0 = 1.0 + 0.02 * k
        s.run.pin_events += [("PB6", 1, t0, 0), ("PB6", 0, t0 + 0.001, 1)]
    s.run.pin_events += [("PB6", 1, 1.2, 0)]   # after the window
    s.run.vt = 1.1
    s._send_capture() if s.run.vt >= s._capture["t1"] - 1e-9 else None
    m = sent[-1]
    assert m["t"] == "capture" and m["pins"] == ["PB10", "PB6"] and m["edges"]["PB10"] == []
    assert len(m["edges"]["PB6"]) == 10 and m["edges"]["PB6"][0] == [1.0, 1] and not m["truncated"]
    assert s._capture is None


def test_capture_requests_are_checked():
    from simora.live import LiveSession
    s, sent = _capture_session()
    for seconds in (0, 2.5):   # twins: outside the allowed window
        with pytest.raises(ValueError):
            LiveSession.capture(s, seconds)
    LiveSession.capture(s, 0.1, ["PA9"])   # not a watched pin
    LiveSession.capture(s, 0.1)
    LiveSession.capture(s, 0.1)            # a second one while the first runs
    s._apply_inputs()
    errors = [m["error"] for m in sent if m["t"] == "error"]
    assert len(errors) == 2 and "PA9" in errors[0] and "running" in errors[1]
    s2, sent2 = _capture_session(watch=())
    LiveSession.capture(s2, 0.1)           # no watched pins at all
    s2._apply_inputs()
    assert "--watch" in sent2[-1]["error"]


def test_a_slow_browser_gets_the_newest_screen_not_a_queue_of_old_ones():
    from simora.serve import squash
    msgs = [{"t": "tick", "vt": 1}, {"t": "uart", "text": "a"}, {"t": "display", "part": "oled", "vt": 1},
            {"t": "pin", "pin": 2, "level": 1}, {"t": "tick", "vt": 2}, {"t": "display", "part": "lcd2", "vt": 2},
            {"t": "display", "part": "oled", "vt": 3}, {"t": "pin", "pin": 2, "level": 0}, {"t": "tick", "vt": 3}]
    out = squash(msgs)
    # every event (uart text, pin edges) stays, in order; only superseded pictures and ticks go
    assert [m for m in out if m["t"] in ("uart", "pin")] == [msgs[1], msgs[3], msgs[7]]
    assert [m for m in out if m["t"] == "tick"] == [{"t": "tick", "vt": 3}]
    assert [m["part"] for m in out if m["t"] == "display"] == ["lcd2", "oled"]
    assert [m["vt"] for m in out if m["t"] == "display" and m["part"] == "oled"] == [3]
    assert out == [msgs[1], msgs[3], msgs[5], msgs[6], msgs[7], msgs[8]]
    assert squash([msgs[1], msgs[3]]) == [msgs[1], msgs[3]]   # twin: nothing to drop, nothing dropped


def test_a_session_stops_after_many_unmapped_accesses(monkeypatch):
    import pytest
    from simora import live
    monkeypatch.setattr(live, "FAULT_STOP", 3)
    s = live.LiveSession.__new__(live.LiveSession)
    counts = iter([None, {"count": 2, "first": {"access": "ReadByte", "address": "0x20F00000", "pc": "0x8001762"}},
                   {"count": 3, "first": {"access": "ReadByte", "address": "0x20F00000", "pc": "0x8001762"}}])
    s.run = type("R", (), {"engine": type("E", (), {"bus_faults": lambda self: next(counts)})()})()
    s._check_faults()
    s._check_faults()
    with pytest.raises(RuntimeError, match="HardFault"):
        s._check_faults()
