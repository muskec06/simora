# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A small MQTT 3.1.1 (and 3.1) broker for scenarios: CONNECT, UNSUBSCRIBE, SUBSCRIBE (+ and # filters), PUBLISH QoS 0/1, PINGREQ,
DISCONNECT. Records every PUBLISH from a client with virtual time, and lets the runner publish to the
device (send step). Retained messages are kept per topic. No auth, no QoS 2, no persistence."""
import socket
import socketserver
import threading


def _read_len(rfile):
    mult, value = 1, 0
    for _ in range(4):
        b = rfile.read(1)
        if not b:
            raise EOFError
        value += (b[0] & 0x7F) * mult
        if not b[0] & 0x80:
            return value
        mult *= 128
    raise ValueError("bad remaining length")


def _enc_len(n):
    out = bytearray()
    while True:
        b, n = n % 128, n // 128
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _str(b, i):
    n = int.from_bytes(b[i:i + 2], "big")
    return b[i + 2:i + 2 + n].decode(errors="replace"), i + 2 + n


def topic_matches(flt: str, topic: str) -> bool:
    f, t = flt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if part == "#":
            return True
        if i >= len(t) or (part != "+" and part != t[i]):
            return False
    return len(f) == len(t)


def publish_packet(topic: str, payload: bytes, retain=False) -> bytes:
    tb = topic.encode()
    body = len(tb).to_bytes(2, "big") + tb + payload
    return bytes([0x30 | (1 if retain else 0)]) + _enc_len(len(body)) + body


class MqttBroker:
    def __init__(self, clock):
        self.clock = clock
        self.messages = []   # dicts: at_s, client, topic, payload, qos, retain
        self.clients = {}    # client id -> (socket, [filters])
        self.connects = []   # dicts: at_s, client, protocol ("MQTT" / "MQIsdp"), level
        self.retained = {}
        self.lock = threading.Lock()
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                super().setup()

            def handle(self):
                cid, filters = None, []
                try:
                    while True:
                        h = self.rfile.read(1)
                        if not h:
                            break
                        kind, flags = h[0] >> 4, h[0] & 0x0F
                        body = self.rfile.read(_read_len(self.rfile))
                        if kind == 1:   # CONNECT: "MQTT" level 4 (3.1.1) or "MQIsdp" level 3 (3.1, Quectel's default)
                            name, i = _str(body, 0)
                            level = body[i]
                            cid, _ = _str(body, i + 4)   # level, flags, keepalive
                            with outer.lock:
                                outer.clients[cid] = (self.request, filters)
                                outer.connects.append({"at_s": outer.clock(), "client": cid, "protocol": name,
                                                       "level": level})
                            self.wfile.write(b"\x20\x02\x00\x00")
                        elif kind == 3:   # PUBLISH
                            qos, retain = (flags >> 1) & 3, flags & 1
                            topic, i = _str(body, 0)
                            pid = body[i:i + 2] if qos else b""
                            payload = body[i + (2 if qos else 0):]
                            outer._route(cid, topic, payload, qos, retain)
                            if qos == 1:
                                self.wfile.write(b"\x40\x02" + pid)
                        elif kind == 8:   # SUBSCRIBE
                            pid, i, granted = body[:2], 2, bytearray()
                            while i < len(body):
                                flt, i = _str(body, i)
                                granted.append(min(body[i], 1))
                                i += 1
                                filters.append(flt)
                            self.wfile.write(bytes([0x90]) + _enc_len(2 + len(granted)) + pid + bytes(granted))
                            with outer.lock:
                                for t, p in outer.retained.items():
                                    if any(topic_matches(f, t) for f in filters):
                                        self.request.sendall(publish_packet(t, p, retain=True))
                        elif kind == 10:   # UNSUBSCRIBE
                            pid, i = body[:2], 2
                            while i < len(body):
                                flt, i = _str(body, i)
                                if flt in filters:
                                    filters.remove(flt)
                            self.wfile.write(b"\xb0\x02" + pid)
                        elif kind == 12:   # PINGREQ
                            self.wfile.write(b"\xd0\x00")
                        elif kind == 14:   # DISCONNECT
                            break
                        self.wfile.flush()
                except (EOFError, ConnectionError, ValueError):
                    pass
                finally:
                    with outer.lock:
                        if cid in outer.clients and outer.clients[cid][0] is self.request:
                            del outer.clients[cid]

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _route(self, cid, topic, payload: bytes, qos=0, retain=False):
        with self.lock:
            if cid is not None:
                self.messages.append({"at_s": self.clock(), "client": cid, "topic": topic,
                                      "payload": payload.decode(errors="replace"), "qos": qos, "retain": bool(retain)})
            if retain:
                self.retained[topic] = payload
            targets = [s for c, (s, fl) in self.clients.items() if any(topic_matches(f, topic) for f in fl)]
        pkt = publish_packet(topic, payload)
        for s in targets:
            try:
                s.sendall(pkt)
            except OSError:
                pass

    def publish(self, topic: str, payload: str, retain=False):
        """From the scenario to the device (not recorded as a device message)."""
        self._route(None, topic, payload.encode(), 0, retain)

    def subscribers(self, topic: str) -> int:
        with self.lock:
            return sum(1 for _, fl in self.clients.values() if any(topic_matches(f, topic) for f in fl))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
