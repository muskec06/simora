# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The other end of a LoRa link (phase 22/04): a gateway or another node with fixed settings, for a radio on the board (models/sx1262.py).

Scenario:
    services:
      lora: {frequency_hz: 868100000, sf: 7, bw_khz: 125}    # what the other end is set to; more: cr, sync, preamble, crc, invert_iq
    steps:
      - expect: {lora: {data: '^T 21'}, within: 2s}          # a packet that the other end received
      - send: {lora: {data: "LED on"}}                       # it sends; optional rssi_dbm, snr_db, corrupt: true (a wrong CRC)

A packet arrives only when both ends agree on frequency (within a quarter of the bandwidth), spreading factor, bandwidth, sync word, header type and IQ
polarity, as on the air; the settings that differ are in the report. Every packet lasts its time on air (the data sheet's formula). Several radios on one
board hear each other too. Not modelled: range, noise, fading, collisions, LoRaWAN."""
import math

SYNC = {"private": 0x1424, "public": 0x3444}
DEFAULTS = {"frequency_hz": 868100000, "sf": 7, "bw_khz": 125, "cr": 5, "sync": "private", "preamble": 8, "crc": True, "invert_iq": False}
BANDWIDTHS = {7.8: 7812.5, 10.4: 10416.7, 15.6: 15625.0, 20.8: 20833.3, 31.25: 31250.0, 41.7: 41666.7, 62.5: 62500.0, 125: 125000.0, 250: 250000.0, 500: 500000.0}


def symbol_s(sf: int, bw_hz: float) -> float:
    return 2 ** sf / bw_hz


def air_symbols(sf: int, cr: int, preamble: int, length: int, crc: bool, explicit: bool, ldro: bool) -> float:
    """Number of symbols of a packet, 6.1.4; cr 1..4 for 4/5..4/8."""
    bits = 8 * length + (16 if crc else 0) - 4 * sf + (20 if explicit else 0)
    if sf <= 6:
        return preamble + 6.25 + 8 + math.ceil(max(bits, 0) / (4 * sf)) * (cr + 4)
    return preamble + 4.25 + 8 + math.ceil(max(bits + 8, 0) / (4 * (sf - 2 if ldro else sf))) * (cr + 4)


class LoraAir:
    def __init__(self, clock, spec: dict | None = None):
        self.clock, s = clock, {**DEFAULTS, **(spec or {})}
        sync = s["sync"]
        if s["bw_khz"] not in BANDWIDTHS:
            raise ValueError(f"services.lora.bw_khz: {s['bw_khz']} is no LoRa bandwidth ({', '.join(map(str, BANDWIDTHS))})")
        bw = BANDWIDTHS[s["bw_khz"]]
        self.settings = {"frequency_hz": s["frequency_hz"], "sf": s["sf"], "bw_hz": bw, "cr": s["cr"], "sync": SYNC.get(sync, sync), "preamble": s["preamble"],
                         "crc": s["crc"], "invert_iq": s["invert_iq"], "explicit": True, "ldro": 2 ** s["sf"] / bw >= 0.01638}   # 6.1.1.4
        self.radios = []      # models with attach_air
        self.packets = []     # {at_s, dir "rx" (from the device) | "tx", data, hex, air_ms, lost: why the receiver did not hear it, ...}
        self.flying = []

    def attach(self, model):
        self.radios.append(model)
        model.attach_air(self)

    def note(self, at: float, text: str):
        self.packets.append({"at_s": round(at, 4), "dir": "note", "text": text})

    def on_air(self, now: float) -> list:
        self.flying = [p for p in self.flying if p["start"] + p["air_s"] > now]
        return self.flying

    def mismatch(self, p: dict) -> str:
        """Why the other end does not hear the device's packet."""
        s = self.settings
        if p["power_dbm"] is None:
            return "nothing went out: SetPaConfig chose the SX1261's amplifier (deviceSel 1)"
        if abs(p["frequency_hz"] - s["frequency_hz"]) > s["bw_hz"] / 4:
            return f"sent on {p['frequency_hz'] / 1e6:.3f} MHz, the other end listens on {s['frequency_hz'] / 1e6:.3f} MHz"
        for k, label in (("sf", "SF"), ("bw_hz", "a bandwidth (Hz) of "), ("sync", "sync word "), ("invert_iq", "inverted IQ "), ("explicit", "an explicit header ")):
            if p[k] != s[k]:
                a, b = (hex(p[k]), hex(s[k])) if k == "sync" else (p[k], s[k])
                return f"sent with {label}{a}, the other end is set to {b}"
        return ""

    def _entry(self, direction: str, p: dict, at: float) -> dict:
        e = {"at_s": round(at, 4), "dir": direction, "data": p["data"].decode(errors="replace"), "hex": p["data"].hex(" "), "air_ms": round(p["air_s"] * 1000, 3),
             "sf": p["sf"], "bw_khz": round(p["bw_hz"] / 1000, 2), "frequency_hz": p["frequency_hz"]}
        self.packets.append(e)
        return e

    def from_device(self, model, p: dict):
        """A radio of the board has sent this packet to its end."""
        e = self._entry("rx", p, p["start"] + p["air_s"])
        e["power_dbm"] = p["power_dbm"]
        if lost := self.mismatch(p):
            e["lost"] = lost
        # another radio of the same board: told when the packet is over, it hears it a moment later
        for other in self.radios:
            if other is not model and p["power_dbm"] is not None:
                q = {**p, "start": max(other.now, p["start"]), "rssi_dbm": -40, "snr_db": 10}
                other.receive(q)

    def send(self, m: dict) -> None:
        s = self.settings
        data = bytes(m["bytes"]) if "bytes" in m else m["data"].encode()
        air_s = air_symbols(s["sf"], s["cr"] - 4, s["preamble"], len(data), s["crc"], True, s["ldro"]) * symbol_s(s["sf"], s["bw_hz"])
        for model in self.radios:
            now = self.clock()
            p = {**s, "data": data, "start": now, "air_s": air_s, "rssi_dbm": m.get("rssi_dbm", -80), "snr_db": m.get("snr_db", 8), "corrupt": m.get("corrupt", False)}
            self.flying.append(p)
            model.now = max(model.now, now)
            model.receive(p)
            self._entry("tx", p, now)
            self.packets[-1]["packet"] = p

    def received(self) -> list:
        """What the other end got."""
        return [p for p in self.packets if p["dir"] == "rx" and not p.get("lost")]

    def log(self) -> list:
        """For the report: a sent packet with the reason when no radio took it."""
        out = []
        for e in self.packets:
            p = e.get("packet")
            out.append({**{k: v for k, v in e.items() if k != "packet"},
                        **({} if p is None else {"lost": p.get("lost") or "the radio stopped listening before its end"} if not p.get("heard") else {})})
        return out

    def close(self):
        pass
