# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A scenario step in one line, for the report and the terminal."""
from .faults import text
from .signals import label


def _describe(st: dict) -> str:
    if "expect" in st:
        e = st["expect"]
        if "uart" in e:
            return ("no " if e.get("absent") else "") + f"uart /{e['uart']}/" + (
                (" for " if e.get("absent") else " within ") + str(e["within"]) if "within" in e else "")
        if "pwm" in e:
            w = e["pwm"]
            return ("no " if e.get("absent") else "") + f"pwm {w['pin']}" + (f" duty {w['duty']}" if "duty" in w else "") + (
                f" hz {w['hz']}" if "hz" in w else "") + (f" for {e['within']}" if e.get("absent") else "")
        if "motor" in e:
            w = e["motor"]
            return f"motor {w['device']}" + (f" {w['mode']}" if "mode" in w else "") + (f" {w['rpm'][0]}..{w['rpm'][1]} rpm" if "rpm" in w else "")
        if "dac" in e:
            w = e["dac"]
            return f"dac {w['pin']}" + "".join(f" {k} {w[k]}" for k in ("mv", "min", "max") if k in w)
        if "ws2812" in e:
            return f"ws2812 {e['ws2812']['pin']} {' '.join(e['ws2812']['leds'])}"
        if "display" in e:
            d = e["display"]
            return f"display {d['device']}" + "".join(f" {k} {d[k]}" for k in ("powered", "lit", "sha256") if k in d)
        for kind in ("i2c", "spi"):
            if kind in e:
                return f"{kind} {e[kind]['device']} write " + " ".join(f"{b:02X}" for b in e[kind]["write"])
        if "http" in e:
            h = e["http"]
            return "http " + " ".join(x for x in (h.get("method"), h.get("path") and f"/{h['path']}/",
                                                   h.get("body") and f"body /{h['body']}/") if x)
        if "pin" in e:
            p = e["pin"]
            return f"pin {p['name']} " + (p["edge"] if "edge" in p else f"= {p['level']}")
        if "mqtt" in e:
            return f"mqtt {e['mqtt']['topic']}" + (f" /{e['mqtt']['payload']}/" if "payload" in e["mqtt"] else "")
        if "lora" in e:
            return "lora" + "".join(f" {k} /{v}/" for k, v in e["lora"].items())
        if "espnow" in e:
            w = e["espnow"]
            return f"espnow {w.get('to', 'any')}" + (f" /{w['data']}/" if "data" in w else "")
        if "ble" in e:
            return "ble " + " ".join(f"{k}" if v is True else f"{k} /{v}/" for k, v in e["ble"].items())
        if "gps" in e:
            return "gps received /" + e["gps"]["received"] + "/"
        if "modem" in e:
            return "modem " + " ".join(f"{k} /{v}/" for k, v in e["modem"].items())
        if "modbus" in e:
            return "modbus " + " ".join(f"{k} {v}" for k, v in e["modbus"].items())
        if "can" in e:
            c = e["can"]
            return f"can {c['id']:x}" + (" " + " ".join(f"{b:02x}" for b in c["data"]) if "data" in c else "")
        if "file" in e:
            f = e["file"]
            return f"file {f['device']}:{f['path']}" + (" missing" if f.get("missing") else f" /{f.get('contains', '')}/")
    if "power" in st:
        return "power cycle"
    if "supply" in st:
        return f"supply {st['supply']:g} V"
    if "usb" in st:
        return f"usb {st['usb']}"
    if "fault" in st:
        return "fault " + ", ".join(f"{k} {text(v)}" for k, v in st["fault"].items())
    if "file" in st:
        return f"file {st['file']['device']}:{st['file']['path']} ({len(st['file']['data'])} bytes)"
    if "gps" in st:
        return "gps " + ", ".join(f"{k}={v}" for k, v in st["gps"].items())
    if "modem" in st:
        return "modem " + ", ".join(f"{k}={v}" for k, v in st["modem"].items())
    if "modbus" in st:
        m = st["modbus"]
        return f"modbus {m['device']} " + ", ".join(f"{t}[{b['start']}..]={b['values']}" for t, b in m.items() if t != "device")
    if "analog" in st:
        return "analog " + ", ".join(f"{p}={label(v)}{'' if isinstance(v, dict) else ' V'}" for p, v in st["analog"].items())
    if "drive" in st:
        def wave(v):
            return f"{v['hz']:g} Hz" + (f", {v['duty']:.0%} high" if "duty" in v else "") + (f", {v['pulses']} pulses" if "pulses" in v else "")
        return "drive " + ", ".join(f"{p}={wave(v) if isinstance(v, dict) else v}" for p, v in st["drive"].items())
    if "link" in st:
        return f"link {st['link']}"
    if st.get("hibernate"):
        return "hibernate and wake"
    if "request" in st and "ws" in st["request"]:
        w = st["request"]["ws"]
        sent = w.get("send", [])
        sent = [sent] if isinstance(sent, str) else sent
        return f"websocket :{w['port']}{w['path']}" + "".join(f" send {m!r}" for m in sent) \
            + (f" /{w['reply']}/" if "reply" in w else "") + (f" status {w['status']}" if "status" in w else "")
    if "request" in st:
        h = st["request"]["http"]
        return f"request {h.get('method', 'GET')} :{h['port']}{h['path']}" + (f" /{h['reply']}/" if "reply" in h else "")
    if "ble" in st and not isinstance(st["ble"], dict):
        return f"ble {st['ble']}"
    if "send" in st:
        if "can" in st["send"]:
            c = st["send"]["can"]
            return f"send can {c['id']:x} " + " ".join(f"{b:02x}" for b in c.get("data", []))
        if "serial" in st["send"]:
            return f"typed {st['send']['serial'].strip()!r}"
        if "line" in st["send"]:
            m = st["send"]["line"]
            unit = m["uart"].upper() if isinstance(m["uart"], str) else f"UART{m['uart']}"
            return f"on {unit} at {m['baud']:g} baud: " + " ".join(f"{b:02x}" for b in m["bytes"][:16]) + (" ..." if len(m["bytes"]) > 16 else "")
        if "ble" in st["send"]:
            return f"send ble {st['send']['ble']['data']!r}"
        if "lora" in st["send"]:
            m = st["send"]["lora"]
            return f"send lora {m['data'] if 'data' in m else m['bytes']}" + (" with a wrong CRC" if m.get("corrupt") else "")
        if "espnow" in st["send"]:
            m = st["send"]["espnow"]
            return f"send espnow {m['from']} {m['data']}"
        m = st["send"]["mqtt"]
        return f"send mqtt {m['topic']} {m['payload']}"
    if "set" in st:
        return "set " + ", ".join(f"{p}.{k}={label(v)}" for p, kv in st["set"].items() for k, v in kv.items())
    return str(st)
