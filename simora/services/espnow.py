# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""ESP-NOW for simulated ESP32s (S2-12). QEMU emulates no Wi-Fi radio, so Verino's simulation build carries
ESP-NOW packets as UDP datagrams over QEMU's emulated Ethernet to this service at 10.0.2.100:7700 (Verino
verino_espnow.h, decision D-054). The runner plays the other ESP-NOW devices.

Datagrams (first byte the kind, MACs 6 bytes):
  device -> runner  "H" <own mac>                     hello at begin(): the device is listening
                    "S" <to mac> <own mac> <data>     a packet; to ff:ff:ff:ff:ff:ff = broadcast
  runner -> device  "A" <to mac>                      the unicast packet was received (the MAC-level ack)
                    "D" <from mac> <data>             a packet from another device (send step)
A unicast packet is acknowledged when its address is one of the scenario's peers, as a device in range
would; to any other address the sender gets no ack (its send() times out, as on the air).
"""
import socket

from . import GUEST_IP

PORT = 7700
BROADCAST = b"\xff" * 6


def mac_bytes(text: str) -> bytes:
    return bytes(int(x, 16) for x in text.split(":"))


def mac_text(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


class EspNowService:
    def __init__(self, net, clock, peers=()):
        self.net, self.clock = net, clock
        self.peers = {mac_bytes(p) for p in peers}
        self.device = None      # the device's MAC once it said hello
        self.packets = []       # what the device sent: dicts at_s, to, src, data, acked
        self.key = (socket.inet_aton(GUEST_IP), PORT)
        net.handlers[self.key] = self._from_device

    def _from_device(self, payload: bytes):
        if payload[:1] == b"H" and len(payload) >= 7:
            self.device = payload[1:7]
            return None
        if payload[:1] != b"S" or len(payload) < 13:
            return None
        to, src, data = payload[1:7], payload[7:13], payload[13:]
        self.device = src
        acked = to != BROADCAST and to in self.peers
        self.packets.append({"at_s": round(self.clock(), 3), "to": "broadcast" if to == BROADCAST else mac_text(to),
                             "src": mac_text(src), "data": data.decode(errors="replace"), "acked": acked})
        return b"A" + to if acked else None

    def send(self, from_mac: str, data: str) -> bool:
        """A packet from another device to the simulated one; False when the device has not started ESP-NOW."""
        return self.net.push(self.key, b"D" + mac_bytes(from_mac) + data.encode())

    def close(self):
        pass
