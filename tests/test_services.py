# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Scenario network services on the host: HTTP stub routes and records; MQTT broker connects, routes,
acknowledges QoS 1, keeps retained messages and records what clients publish."""
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.services.http import HttpStub  # noqa: E402
from simora.services.mqtt import MqttBroker, _enc_len, topic_matches  # noqa: E402


def clock():
    return 1.5


def test_http_routes_and_records():
    s = HttpStub([{"path": "/hello", "body": "hi\n"}, {"method": "POST", "path": "/data", "status": 201}], clock)
    try:
        base = f"http://127.0.0.1:{s.port}"
        assert urllib.request.urlopen(base + "/hello").read() == b"hi\n"
        r = urllib.request.urlopen(urllib.request.Request(base + "/data?x=1", data=b"t=21.5", method="POST"))
        assert r.status == 201
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/nope")
        assert e.value.code == 404
        assert [(q["method"], q["path"], q["body"], q["status"], q["at_s"]) for q in s.requests] == [
            ("GET", "/hello", "", 200, 1.5), ("POST", "/data?x=1", "t=21.5", 201, 1.5), ("GET", "/nope", "", 404, 1.5)]
    finally:
        s.close()


@pytest.mark.parametrize("flt,topic,ok", [
    ("a/b", "a/b", True), ("a/+", "a/b", True), ("a/+", "a/b/c", False), ("a/#", "a/b/c", True),
    ("#", "x", True), ("a/b", "a/c", False), ("+/b", "a/b", True), ("a/b/c", "a/b", False)])
def test_topic_filters(flt, topic, ok):
    assert topic_matches(flt, topic) is ok


class Client:
    """Just enough MQTT 3.1.1 for the tests."""

    def __init__(self, port, cid):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=2)
        name = b"\x00\x04MQTT\x04\x02\x00\x3c"
        body = name + len(cid).to_bytes(2, "big") + cid.encode()
        self.s.sendall(b"\x10" + _enc_len(len(body)) + body)
        assert self.read() == (2, b"\x00\x00")

    def read(self):
        h = self.s.recv(1)
        n, mult = 0, 1
        while True:
            b = self.s.recv(1)[0]
            n += (b & 0x7F) * mult
            mult *= 128
            if not b & 0x80:
                break
        body = b""
        while len(body) < n:
            body += self.s.recv(n - len(body))
        return h[0] >> 4, body

    def subscribe(self, flt):
        body = b"\x00\x01" + len(flt).to_bytes(2, "big") + flt.encode() + b"\x01"
        self.s.sendall(b"\x82" + _enc_len(len(body)) + body)
        assert self.read() == (9, b"\x00\x01\x01")

    def publish(self, topic, payload, qos=0, retain=False):
        body = len(topic).to_bytes(2, "big") + topic.encode() + (b"\x00\x07" if qos else b"") + payload.encode()
        self.s.sendall(bytes([0x30 | (qos << 1) | int(retain)]) + _enc_len(len(body)) + body)
        if qos:
            assert self.read() == (4, b"\x00\x07")


def wait(cond):
    for _ in range(100):
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_mqtt_routes_records_and_acks():
    b = MqttBroker(clock)
    try:
        dev, other = Client(b.port, "dev"), Client(b.port, "other")
        other.subscribe("sensors/#")
        dev.publish("sensors/t", "21.5", qos=1)
        kind, body = other.read()
        assert kind == 3 and body.endswith(b"sensors/t21.5")
        assert wait(lambda: len(b.messages) == 1)
        assert b.messages[0] == {"at_s": 1.5, "client": "dev", "topic": "sensors/t", "payload": "21.5", "qos": 1, "retain": False}
        dev.subscribe("cmd")
        assert b.subscribers("cmd") == 1
        b.publish("cmd", "on")   # from the scenario: delivered, not recorded as a device message
        kind, body = dev.read()
        assert kind == 3 and body == b"\x00\x03cmdon"
        assert len(b.messages) == 1
    finally:
        b.close()


def test_mqtt_retained_reaches_late_subscriber():
    b = MqttBroker(clock)
    try:
        Client(b.port, "a").publish("cfg", "v1", retain=True)
        assert wait(lambda: len(b.messages) == 1)
        late = Client(b.port, "late")
        late.subscribe("cfg")
        kind, body = late.read()
        assert kind == 3 and body == b"\x00\x03cfgv1"
    finally:
        b.close()
