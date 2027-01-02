# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""User actions on a live session, and their effect on the board (a part of live.LiveSession)."""
import queue
import socket
import threading
import time
from .check import USB
from .faults import can_fail, fail
from .signals import Signal
from .livesignal import MAX_PROBES, bounce_steps

PRESS_S = 0.05   # a finger holds a button longer than this


class LiveInputs:
    ENC_STEP_S = 0.002   # between quadrature transitions when the engine places them in virtual time

    def _schedule_turn(self, r, g, detents: int, after: float) -> float:
        """Schedules a turn's transitions ENC_STEP_S apart, after any still pending; returns when the last lands."""
        from .panel import encoder_steps
        at = max(getattr(r.engine, "clock", r.vt) + 0.005, after)   # after QEMU's own clock, not the slice tag
        prev = (1, 1)
        for a_level, b_level in encoder_steps(detents):
            at += self.ENC_STEP_S
            if a_level != prev[0]:
                r.engine.drive(g["pins"]["a"], a_level, at=at)
            if b_level != prev[1]:
                r.engine.drive(g["pins"]["b"], b_level, at=at)
            prev = (a_level, b_level)
        return at

    TACH_AHEAD_S = 0.25   # QEMU can run ~95 ms past a slice: pulses are placed this far ahead

    TACH_MIN_RPM = 30.0   # below this the tach line rests high

    def _schedule_tach(self, r):
        """A 4-pin fan's tachometer: two pulses a turn (Intel 4-wire fan specification), an open-collector
        square wave on the TACH pin, placed in virtual time ahead of the engine. Renode makes the wave itself
        (PinParts.cs) and hears the new speed."""
        if hasattr(r.engine, "square"):
            for name, tc in self._tach.items():
                rpm = abs(self._motors[name].rpm)
                half = 60.0 / (rpm * 4) if rpm >= self.TACH_MIN_RPM else 0.0
                was = tc.get("half", 0.0)
                if half != was and (not half or not was or abs(half - was) > was / 200):
                    r.engine.square(tc["pin"], half)
                    tc["half"] = half
            return
        for name, tc in self._tach.items():
            rpm = abs(self._motors[name].rpm)
            if rpm < self.TACH_MIN_RPM:
                tc["next"] = None
                continue
            half = 60.0 / (rpm * 4)   # four edges a turn
            now = getattr(r.engine, "clock", r.vt)   # QEMU's own clock: it runs ahead of the slice tags
            t = tc["next"] if tc["next"] is not None and tc["next"] > now + 0.001 else now + 0.002
            n = 0
            while t < now + self.TACH_AHEAD_S and n < 64:
                tc["level"] ^= 1
                r.engine.drive(tc["pin"], tc["level"], at=t)
                t += half
                n += 1
            tc["next"] = t

    def _find_room_sensor(self, name: str, room):
        """The part whose temperature_c the room sets: the one named in its params, else the first one."""
        want = room.p["sensor"]
        with_t = [n for n, m in self.run.models.items() if "temperature_c" in m.spec.get("inputs", {})]
        why = (f"room {name!r}: sensor {want!r} is not a part with a temperature_c input "
               f"({', '.join(with_t) or 'none on the board'})" if want and want not in with_t else
               None if with_t else f"room {name!r}: no temperature sensor part on the board to read the room")
        if why:
            self.emit({"t": "error", "vt": round(self.run.vt, 3), "error": why})
            return None
        return want or with_t[0]

    # --- inputs (any thread) ---
    def set(self, part: str, name: str, value):   # a number, or text (a card's UID): the model checks it
        self.inputs.put(("set", part, name, value if isinstance(value, str) else float(value)))

    def fault(self, part: str, mode: str):   # simora/faults.py: unplugged, noisy, none
        self.inputs.put(("fault", part, mode))

    def power(self):   # off and on again
        self.inputs.put(("power",))

    def drive(self, pin: str, level: int):
        self.inputs.put(("drive", pin, 1 if level else 0))

    def analog(self, pin: str, volts: float):
        self.inputs.put(("analog", pin, float(volts)))

    def usb(self, state: str):
        """The cable of the chip's USB serial unit, when the console is there: plugged, closed or unplugged (docs/limits.md)."""
        if self.run.board.get("uart") != "usb" or self.run.board.get("engine") == "esp-emu":
            raise ValueError("this board's console is not on USB")
        if state not in USB:
            raise ValueError(f"usb: {state!r} (known: {', '.join(USB)})")
        self.inputs.put(("usb", state))

    def timing(self, mode: str):
        """warn: a part that is used before it is ready goes on and tells it; strict: it refuses (model.too_early)."""
        if mode not in ("strict", "warn"):
            raise ValueError(f"timing: {mode!r} (known: strict, warn)")
        self.inputs.put(("timing", mode))

    def supply(self, volts: float):
        """The chip's VDD, on a board that models it."""
        from .check import SUPPLY, has_supply
        if not has_supply(self.run.board):
            raise ValueError("this board's supply voltage is not modelled")
        if not SUPPLY[0] <= float(volts) <= SUPPLY[1]:
            raise ValueError(f"supply: {SUPPLY[0]} to {SUPPLY[1]} V")
        self.inputs.put(("supply", float(volts)))

    def part(self, name: str, value: float, what: str | None = None):
        """A user action on a gpio part: press a button (1/0), turn a pot (0..1), light on an LDR (lux); a part
        with several inputs names one (joystick x, y, press; encoder turn in detents, press; keypad the key; 74HC165
        a..h or byte). A wrong part or input name raises here, so the caller hears of it (the queue would only log).
        A button takes what "bounce:<ms>": the press or release with that much contact bounce."""
        if what and str(what).startswith("bounce:") and self.gpio.get(name, {}).get("type") == "button":
            float(str(what)[7:])
            self.inputs.put(("part", name, float(value), what))
            return
        g = self.gpio.get(name)
        if g is None:
            raise KeyError(f"no gpio part {name!r}; parts: {', '.join(self.gpio) or 'none'}")
        if g["type"] == "keypad":
            keys = self._keypads[name].keys()
            if not what or str(what) not in keys:
                raise KeyError(f"keypad {name!r}: input is the key, one of {' '.join(keys)} (got {what!r})")
        elif g["type"] in ("amux16", "amux8"):
            ins = self._amuxes[name].inputs()
            if str(what or "").lower() not in ins:
                raise KeyError(f"{g['type']} {name!r}: input c0..c{len(ins) - 2} (the channel's volts) or all (got {what!r})")
        elif g["type"] == "shift165":
            from .shiftreg import INPUTS_165
            what = str(what or "byte").lower()
            if what not in INPUTS_165 + ("byte",):
                raise KeyError(f"74HC165 {name!r}: input a..h (one switch, 1 = closed) or byte (got {what!r})")
        elif g["type"] in ("joystick", "encoder") and what:
            from . import panel
            if what not in panel.INPUTS[g["type"]]:
                raise KeyError(f"{g['type']} {name!r} takes {', '.join(panel.INPUTS[g['type']])} (got {what!r})")
        self.inputs.put(("part", name, float(value), *([what] if what else [])))

    def mqtt(self, topic: str, payload: str):
        """Publish on the session's broker as the user (another client): the device gets it if subscribed."""
        self.inputs.put(("mqtt", str(topic), str(payload)))

    def ble(self, action: str, data: str = ""):
        """The page as the phone: connect, disconnect, or write a line to the Nordic UART Service."""
        if action not in ("connect", "disconnect", "write"):
            raise ValueError(f"ble action {action!r}: connect, disconnect or write")
        self.inputs.put(("ble", action, str(data)))

    def http(self, method: str, path: str, body: str = ""):
        """An HTTP request from the page to a server on the device (a port in board.serve, forwarded by QEMU or
        taken by the W5500 model). The answer comes back as an `http` event."""
        method = str(method).upper()
        if method not in ("GET", "POST", "PUT", "DELETE") or not str(path).startswith("/"):
            raise ValueError("http: method GET/POST/PUT/DELETE and a path starting with /")
        self.inputs.put(("http", method, str(path), str(body)))

    def http_route(self, method: str, path: str, status: int = 200, body: str = ""):
        """Sets what the session's HTTP stub answers to `method path` (the device as an HTTP client)."""
        method = str(method).upper()
        if method not in ("GET", "POST", "PUT", "DELETE") or not str(path).startswith("/"):
            raise ValueError("http_route: method GET/POST/PUT/DELETE and a path starting with /")
        if not 100 <= int(status) <= 599:
            raise ValueError("http_route: status 100..599")
        self.inputs.put(("http_route", method, str(path), int(status), str(body)))

    def _http_thread(self, port: int, host_port: int, method: str, path: str, body: str):
        res = {"port": port, "method": method, "path": path}
        deadline = time.time() + 10   # wall time: the device may still be starting its server
        while time.time() < deadline and not self.stop_event.is_set():
            try:
                with socket.create_connection(("127.0.0.1", host_port), timeout=5) as c:
                    c.sendall((f"{method} {path} HTTP/1.0\r\nHost: device\r\nAccept-Encoding: gzip\r\n"
                               f"Content-Length: {len(body.encode())}\r\n\r\n{body}").encode())
                    data = b""
                    while chunk := c.recv(4096):
                        data += chunk
                if data:
                    from .runner import _http_parts
                    head, text, _ = _http_parts(data)
                    res.update(status=int(head.split(" ", 2)[1]) if head.startswith("HTTP/") else 0, body=text[:1000])
                    break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            res["error"] = f"no answer from the device on port {port} (is the server listening?)"
        self.inputs.put(("http_done", res))

    def can(self, frame: dict):
        """The page as another CAN node: one frame {id, data (0..8 bytes), ext, rtr} onto the bus."""
        f = {"id": int(frame["id"]), "data": [int(b) & 0xFF for b in frame.get("data", [])][:8],
             "ext": bool(frame.get("ext")), "rtr": bool(frame.get("rtr"))}
        if not 0 <= f["id"] <= (0x1FFFFFFF if f["ext"] else 0x7FF):
            raise ValueError(f"CAN id {f['id']:#x} out of range")
        self.inputs.put(("can", f))

    def modbus(self, device: str, table: str, start: int, values: list):
        """Change a Modbus slave's registers or bits (what the meter measures, a coil a technician sets)."""
        from .services.modbus import TABLES
        if table not in TABLES:
            raise ValueError(f"modbus table {table!r}: one of {', '.join(TABLES)}")
        self.inputs.put(("modbus", str(device), table, int(start), [int(v) for v in values]))

    def modem(self, **kw):
        """The mobile network around the LTE modem: network home/roaming/denied/none, sim ready/absent, csq."""
        bad = set(kw) - {"network", "sim", "csq", "drop_flows"}
        if bad:
            raise ValueError(f"modem: unknown field {sorted(bad)[0]!r} (network, sim, csq, drop_flows)")
        if "drop_flows" in kw and kw["drop_flows"] is not True:
            raise ValueError("modem: drop_flows is true or left out")
        if kw.get("network", "home") not in ("home", "roaming", "denied", "none") or kw.get("sim", "ready") not in ("ready", "absent"):
            raise ValueError("modem: network home/roaming/denied/none, sim ready/absent")
        if "csq" in kw and not (0 <= int(kw["csq"]) <= 31 or int(kw["csq"]) == 99):
            raise ValueError("modem: csq 0..31 or 99")
        self.inputs.put(("modem", dict(kw)))

    def gps(self, **fix):
        """Move the simulated GPS receiver (lat, lon, alt, sats; the next fix carries it)."""
        bad = set(fix) - {"lat", "lon", "alt", "sats"}
        if bad:
            raise ValueError(f"gps: unknown field {sorted(bad)[0]!r} (lat, lon, alt, sats)")
        self.inputs.put(("gps", {k: float(v) for k, v in fix.items()}))

    @property
    def vdd(self) -> float:
        """The board's I/O supply in volts (board key `vdd`, 3.3 V on every board so far)."""
        return float(self.run.board.get("vdd", 3.3))

    def _too_short(self, name, value, waiting) -> bool:
        """A release (or anything after it) less than PRESS_S after the press of the same part, in the board's time: both can arrive within one slice
        of a session that is far behind, and the press would never be seen."""
        if name in waiting:
            return True
        if value:
            self._pressed[name] = self.run.vt
        return not value and self.run.vt < self._pressed.get(name, -PRESS_S) + PRESS_S

    def _apply_inputs(self):
        r, late = self.run, []
        if not hasattr(self, "_pressed"):
            self._pressed = {}
        while True:
            try:
                kind, *a = self.inputs.get_nowait()
            except queue.Empty:
                for x in late:
                    self.inputs.put(x)   # the next slice, ahead of what arrives until then
                return
            if kind == "part" and self._too_short(a[0], a[1], {x[1] for x in late}):
                late.append((kind, *a))
                continue
            try:
                if kind == "pause":
                    self.running.clear()
                    self.emit({"t": "paused", "vt": round(r.vt, 3)})
                elif kind == "resume":
                    r.rt0 = None   # real-time pacing starts again from here, no catching up
                    self.emit({"t": "resumed", "vt": round(r.vt, 3)})
                elif kind == "set":
                    part, name, value = a
                    if part not in r.parts:
                        raise KeyError(f"no part {part!r}")
                    r.parts[part].set_input(name, value)
                    self.emit({"t": "input", "vt": round(r.vt, 3), "part": part, "input": name,
                               "value": r.models[part].inputs.get(name, value) if isinstance(value, str) else value})
                elif kind == "feed":
                    self._feed(*a)
                elif kind == "restore":
                    self._restore(*a)
                elif kind == "coverage":
                    self._coverage_changes(now=True)
                elif kind == "offer":
                    self._offer_update(*a)
                elif kind == "fault":
                    part, mode = a
                    if part not in r.parts or part not in r.models or not can_fail(next((p for p in r.board["parts"] if p["name"] == part), {})):
                        raise KeyError(f"no I2C or SPI part {part!r}")
                    fail(r, part, mode)
                    self.emit({"t": "fault", "vt": round(r.vt, 3), "part": part, "mode": mode})
                elif kind == "power":
                    if not self.running.is_set():
                        raise ValueError("the session is paused: resume it first")
                    self.cut_power()
                elif kind == "stress":
                    if not self.running.is_set():
                        raise ValueError("the session is paused: resume it first")
                    self._run_stress(a[0])
                elif kind == "battery":
                    self._battery_again()
                elif kind == "drive":
                    self.world(a[0], "drive", a[0], a[1])
                    self.emit({"t": "drive", "vt": round(r.vt, 3), "pin": a[0], "level": a[1]})
                elif kind == "analog":
                    self.world(a[0], "analog", a[0], a[1])
                    self.emit({"t": "analog", "vt": round(r.vt, 3), "pin": a[0], "volts": a[1]})
                elif kind == "supply":
                    self.set_supply(a[0])
                elif kind == "timing":
                    for m in r.models.values():
                        m.warn = a[0] == "warn"
                    for p in r.parts.values():
                        if hasattr(p.model, "onewire"):   # the engine plays this part: it is told again
                            p.dirty = True
                    self.emit({"t": "timing", "vt": round(r.vt, 3), "mode": a[0]})
                elif kind == "usb":
                    self.world("USB", "usb", "USB", a[0])
                    self.emit({"t": "usb", "vt": round(r.vt, 3), "state": a[0]})
                elif kind == "mqtt":
                    if "mqtt" not in r.services:
                        raise KeyError("no MQTT broker in this session (add an Ethernet part or network)")
                    r.services["mqtt"].publish(a[0], a[1])
                    self.emit({"t": "mqtt", "vt": round(r.vt, 3), "client": "user", "topic": a[0], "payload": a[1],
                               "retain": False})
                elif kind == "http":
                    served = getattr(r, "served", {}) or {}
                    if not served:
                        raise KeyError("no server port in this session (the app has no vr::net::TcpServer)")
                    port = next(iter(served))
                    self.emit({"t": "http", "vt": round(r.vt, 3), "kind": "request", "port": port, "method": a[0],
                               "path": a[1], **({"body": a[2]} if a[2] else {})})
                    threading.Thread(target=self._http_thread, args=(port, served[port], *a), daemon=True).start()
                elif kind == "http_route":
                    stub = r.services.get("http")
                    if not stub:
                        raise KeyError("no HTTP stub in this session (add a network or an Ethernet part)")
                    route = {"method": a[0], "path": a[1], "status": a[2], "body": a[3]}
                    with stub.lock:
                        stub.routes = [q for q in stub.routes if (q.get("method", "GET"), q["path"]) != (a[0], a[1])]
                        stub.routes.append(route)
                    self.emit({"t": "http", "vt": round(r.vt, 3), "kind": "route", **route})
                elif kind == "http_done":
                    res = a[0]
                    if "error" in res:
                        raise ConnectionError(res["error"])
                    self.emit({"t": "http", "vt": round(r.vt, 3), "kind": "reply", **res})
                elif kind == "ble":
                    if "ble" not in r.services:
                        raise KeyError("no BLE controller in this session (the app does not use vr::ble)")
                    c = r.services["ble"]
                    if a[0] == "connect":
                        if not c.connect():
                            raise ValueError("BLE connect: the device is not advertising (or a phone is connected)")
                    elif a[0] == "disconnect":
                        c.disconnect()
                    elif not c.write(a[1].encode()):
                        raise ValueError("BLE write: no phone connected, or the service is not ready")
                    self.emit({"t": "ble", "vt": round(r.vt, 3), "kind": "user_" + a[0], **({"data": a[1]} if a[1] else {})})
                elif kind in ("can", "modbus", "gps", "modem") and kind not in r.services:
                    raise KeyError(f"no {kind} service in this session (add services.{kind} to the session file)")
                elif kind == "can":
                    if not r.services["can"].send(a[0]):   # logged by the service: streamed with the bus traffic
                        raise ConnectionError("CAN: the device's controller is not on the bus yet")
                elif kind == "modbus":
                    dev, table, start, values = a
                    if dev not in r.services["modbus"].devices:
                        raise KeyError(f"no modbus device {dev!r}")
                    r.services["modbus"].set(dev, {table: {"start": start, "values": values}})
                    self.emit({"t": "modbus", "vt": round(r.vt, 3), "kind": "user_set", "device": dev, "table": table,
                               "addr": start, "values": values})
                elif kind == "modem":
                    r.services["modem"].set(**a[0])
                    self.emit({"t": "modem", "vt": round(r.vt, 3), "kind": "user_set", **a[0]})
                elif kind == "gps":
                    r.services["gps"].set(**a[0])
                    self.emit({"t": "gps", "vt": round(r.vt, 3), "kind": "user_move", **a[0]})
                elif kind == "probe":
                    pin, on = a[0], a[1]
                    if on and pin not in self._probes and len(self._probes) >= MAX_PROBES:
                        raise ValueError(f"probe: at most {MAX_PROBES} pins at once")
                    if on:
                        if pin not in self._probes:   # its level as of the edges the meters have read
                            self._probe_lv[pin] = next((lv for p, lv, at, prev in reversed(r.pin_events[:self._probe_pn])
                                                        if p == pin), None)
                        self._probes.setdefault(pin, None)
                    else:
                        self._probes.pop(pin, None)
                    self.emit({"t": "probe", "vt": round(r.vt, 3), "pin": pin, "on": on})
                elif kind == "capture":
                    if self._capture:
                        raise ValueError("capture: one is running already")
                    pins = a[1] or list(r.watch)
                    bad = [p for p in pins if p not in r.watch]
                    if not pins or bad:
                        raise KeyError(f"capture: {bad[0] if bad else 'no'} watched pin" + (" (simora serve --watch ...)" if not pins else ""))
                    self._capture = {"t0": r.vt, "t1": r.vt + a[0], "pins": pins, "n0": len(r.pin_events),
                                     "start": {p: r.pin_level.get(p) for p in pins}}
                elif kind == "part":
                    from .gpioparts import to_pin
                    if a[0] not in self.gpio:
                        raise KeyError(f"no gpio part {a[0]!r}")
                    g = self.gpio[a[0]]
                    what = a[2] if len(a) > 2 else None
                    if g["type"] == "keypad":   # a key held (1) or let go (0), named by its label ("5", "#")
                        kp = self._keypads[g["name"]]
                        kp.set(str(what or ""), a[1])
                        pins = g["pins"]
                        self.world(g["name"], "arm_keypad", r._kp_slot[g["name"]], [pins[k] for k in sorted(pins) if k.startswith("r")],
                                   [pins[k] for k in sorted(pins) if k.startswith("c")], kp.mask())
                        self.emit({"t": "part", "vt": round(r.vt, 3), "name": g["name"], "state": kp.state()})
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": what})
                        continue
                    if g["type"] in ("amux16", "amux8"):   # a channel's voltage (or all of them)
                        am = self._amuxes[g["name"]]
                        am.set(what, a[1])
                        pins = g["pins"]
                        self.world(g["name"], "arm_amux", r._am_slot[g["name"]], [pins[k] for k in am.sel_roles()], pins["sig"], am.volts)
                        self.emit({"t": "part", "vt": round(r.vt, 3), "name": g["name"], "state": am.state()})
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": what})
                        continue
                    if g["type"] == "shift165":   # a switch A..H closed (1) or open, or all of them as "byte"
                        sr = self._shiftins[g["name"]]
                        sr.set(what or "byte", a[1])
                        pins = g["pins"]
                        self.world(g["name"], "arm_shift165", pins["sh_ld"], pins["clk"], pins["qh"], sr.data())
                        self.emit({"t": "part", "vt": round(r.vt, 3), "name": g["name"], "state": sr.state()})
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1],
                                   "what": what or "byte"})
                        continue
                    if g["type"] in ("joystick", "encoder"):
                        from . import panel
                        what = what or panel.INPUTS[g["type"]][0]
                        if what not in panel.INPUTS[g["type"]]:
                            raise KeyError(f"{g['type']} {g['name']!r} takes {', '.join(panel.INPUTS[g['type']])}")
                        if what == "press":
                            self.world(g["pins"]["sw"], "drive", g["pins"]["sw"], 0 if a[1] else 1)
                        elif what == "turn" and getattr(r.engine, "schedules_inputs", False):
                            # QEMU: every transition at its own virtual time, 2 ms apart (a brisk hand)
                            self._enc_at[g["name"]] = self._schedule_turn(r, g, int(a[1]), self._enc_at.get(g["name"], 0))
                        elif what == "turn":
                            self._enc_queue[g["name"]] += panel.encoder_steps(int(a[1]))
                        else:
                            self.world(g["pins"][what], "analog", g["pins"][what], panel.joystick_volts(self._panel[g["name"]], a[1]))
                        self._panel_in[g["name"]][what] = a[1]
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": what})
                        continue
                    if g["type"] == "room":    # the user's outside temperature, degrees C
                        self._rooms[g["name"]].ambient = float(a[1])
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": "ambient C"})
                        continue
                    if g["type"] == "tank":    # the user's drain valve, 0..1 of drain_lpm
                        self._tanks[g["name"]].drain = max(0.0, min(1.0, a[1]))
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": "drain"})
                        continue
                    if g["type"] == "motor":   # the user's load slider, 0..1 of the stall load
                        self._motors[g["name"]].load = max(0.0, min(1.0, a[1]))
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": "load"})
                        continue
                    how, v = to_pin(g, a[1])
                    bounce = float(a[2][7:]) if g["type"] == "button" and len(a) > 2 and str(a[2]).startswith("bounce:") else 0
                    if bounce > 0 and not g.get("via") and hasattr(r.engine, "drive_burst"):
                        r.engine.drive_burst(g["pin"], bounce_steps(int(v), bounce / 1000))
                        self._world[g["pin"]] = ("drive", (g["pin"], v))
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], how: v,
                                   "bounce_ms": bounce})
                        continue
                    if g.get("via"):   # a button on an expander pin: its level goes into the chip's outside levels
                        from . import expanders
                        part = r.parts[g["via"]["part"]]
                        with part.lock:
                            expanders.drive(r.models[g["via"]["part"]], g["via"]["model"], g["via"]["pin"], int(v))
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], how: v})
                        continue
                    self.world(g["pin"], how, g["pin"], v)
                    self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1],
                               how: v})
            except Exception as ex:   # a bad input is the client's mistake: report it, keep running
                self.emit({"t": "error", "vt": round(r.vt, 3), "input": [kind, *(str(x) if isinstance(x, Signal) else x for x in a)], "error": str(ex)})
