# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What a live session reports after each slice: pins, parts, displays, traffic (a part of live.LiveSession)."""
import base64
import hashlib
from .livesignal import CAPTURE_MAX_EDGES, EDGES_AS_PWM, is_ws2812, pack_rows, pwm_ended, pwm_of, ws2812_frame


class LiveChanges:
    def _motor_input(self, pin: str, at: float, level=None, pwm=None):
        """A motor driver input changed at virtual time `at`: run the motor up to then, then the new drive."""
        name, role = self._motor_pin[pin]
        m = self._motors[name]
        if at > self._motor_t[name]:
            m.step(at - self._motor_t[name])
            self._motor_t[name] = at
        self._motor_high[name][role] = pwm[0] / 100 if pwm else float(level or 0)
        m.set_drive(self._motor_high[name])

    _chip_motors = {}   # part name -> model of a motor driver chip (drv8830), which runs its motor; set at the start

    def _motor_states(self, vt: float):
        """Run every motor to vt; send its state when the mode changed, the speed moved by a whole rpm, or it
        turns (the angle, at most every 0.1 s of virtual time)."""
        for name, m in self._motors.items():
            if name in self._chip_motors:   # behind a driver chip: its model runs the motor
                with self.run.parts[name].lock:
                    s = self._chip_motors[name].motor_state()
            else:
                if vt > self._motor_t[name]:
                    m.step(vt - self._motor_t[name])
                    self._motor_t[name] = vt
                s = m.state()
            last = self._motor_sent.get(name)
            if (last is None or last[1]["mode"] != s["mode"] or abs(last[1]["rpm"] - s["rpm"]) >= 1
                    or (s["rpm"] and vt - last[0] >= 0.1) or last[1]["load"] != s["load"]
                    or last[1].get("fault") != s.get("fault")):
                self._motor_sent[name] = (vt, s)
                self.emit({"t": "part", "vt": vt, "name": name, "state": s})

    def _part_state(self, pin: str, vt: float, level=None, pwm=None):
        if pin in self._seg_pin:   # a segment: lit by its level (PWM: lit unless off the whole time)
            name, role = self._seg_pin[pin]
            self._seg_level[name][role] = (1 if pwm[0] > 0 else 0) if pwm else int(level or 0)
            return
        if pin in self._room_pin:   # heater or fan: run the room up to the change, then the new power
            name, role = self._room_pin[pin]
            if vt > self._room_t[name]:
                self._rooms[name].step(vt - self._room_t[name])
                self._room_t[name] = vt
            self._rooms[name].set(role, pwm[0] / 100 if pwm else float(level or 0))
            return
        if pin in self._tank_pin:   # the pump: run the tank up to the change, then the new flow
            name = self._tank_pin[pin]
            if vt > self._tank_t[name]:
                self._tanks[name].step(vt - self._tank_t[name])
                self._tank_t[name] = vt
            self._tanks[name].set_pump(pwm[0] / 100 if pwm else float(level or 0))
            return
        if pin in self._motor_pin:
            self._motor_input(pin, vt, level=level, pwm=pwm)
            return
        g = self._gpio_out.get(pin)
        if not g:
            return
        from .gpioparts import from_pin, from_pwm
        state = from_pwm(g, *pwm) if pwm else from_pin(g, level)
        if state:
            self.emit({"t": "part", "vt": vt, "name": g["name"], "state": state})

    def _analog_events(self, t0: float, t1: float) -> list:
        """(pin, volts, session time) put on ADC inputs since the last power-up."""
        return self._signal_events([(p, v, at + getattr(self.run, "t0", 0.0)) for p, v, at in getattr(self.run.engine, "analog_events", ())], t0, t1)

    def _meters(self, t0: float, t1: float):
        from .probe import meter
        r = self.run
        new = r.pin_events[self._probe_pn:]   # only this slice's edges: pin_events grows all session
        self._probe_pn = len(r.pin_events)
        analog = self._analog_events(t0, t1) if self._probes else []
        for pin, last in list(self._probes.items()):
            m = meter(pin, t0, t1, self.vdd, analog=analog, dac=r.dac_events,
                      pwm=r.pwm_events, edges=new, level=self._probe_lv.get(pin))
            for p, lv, at, prev in new:
                if p == pin:
                    self._probe_lv[pin] = lv
            m = m or {"pin": pin, "kind": None}
            key = {k: v for k, v in m.items()}
            if key != last:
                self._probes[pin] = key
                self.emit({"t": "meter", "vt": round(t1, 3), **m})

    def _send_capture(self):
        c, r = self._capture, self.run
        self._capture = None
        edges, cut = {p: [] for p in c["pins"]}, False
        for pin, level, at, prev in r.pin_events[c["n0"]:]:
            if pin in edges and c["t0"] <= at <= c["t1"] and prev != level:
                if len(edges[pin]) >= CAPTURE_MAX_EDGES:
                    cut = True
                    continue
                edges[pin].append([round(at, 9), level])
        summarized = [p for p in c["pins"] if any(pe[0] == p for pe in r.pwm_events)]
        # oscilloscope (S3-09a): every pin's DAC and ADC-input voltages in the window, as [at_s, volts] steps
        # starting with the value at t0, so the page draws volts from the engine's own records
        def volt_steps(events):
            out = {}
            for p, v, at in events:
                if at <= c["t0"]:
                    out[p] = [[round(c["t0"], 9), v]]
                elif at <= c["t1"]:
                    out.setdefault(p, []).append([round(at, 9), v])
            return out
        analog = volt_steps(self._analog_events(c["t0"], c["t1"]))
        dac = volt_steps([(p, mv / 1000, at) for p, mv, at in r.dac_events])
        self.emit({"t": "capture", "vt": round(r.vt, 3), "t0": round(c["t0"], 9), "t1": round(c["t1"], 9),
                   "pins": c["pins"], "start": c["start"], "edges": edges, "truncated": cut, "vdd": self.vdd,
                   **({"analog": analog} if analog else {}), **({"dac": dac} if dac else {}),
                   **({"summarized": summarized} if summarized else {})})

    _floating = set()   # pins of active-low parts that the firmware does not drive yet (set at the start)

    def _driven_events(self, r, events: list) -> list:
        """The slice's pin events without the level 0 that Renode's ports report at the start: an active-low LED on a pin
        that is still an input is off. A pin that becomes an output counts from then on, with an edge or without."""
        if not self._floating or not hasattr(r.engine, "driven"):   # QEMU reports only what the firmware drives
            return events
        events = [e for e in events if e[0] not in self._floating or e[3] is not None]
        moved = {e[0] for e in events} & self._floating
        driven = r.engine.driven(self._floating - moved)
        self._floating = self._floating - moved - driven
        return events + [(p, r.pin_level.get(p, 0), r.vt, None) for p in sorted(driven)]

    def _silent_pwms(self, by_pin: dict, vt: float):
        """A PWM that stopped just before a slice's end looked alive there: when no edge has followed for two periods, it has ended."""
        for pin, (last, hz) in list(self._pwm_open.items()):
            if pin not in by_pin:
                if not pwm_ended([last], hz, vt):
                    continue
                by_pin[pin] = [last]
            del self._pwm_open[pin]

    # --- state after a slice ---
    def _changes(self):
        r = self.run
        vt = round(r.vt, 3)
        for t, line in r.uart[self._uart_n:]:
            self.emit({"t": "uart", "vt": round(t, 3), "line": line})
        self._uart_n = len(r.uart)
        broker = r.services.get("mqtt")
        if broker:   # every message a client published (the user's own are sent when they are applied)
            msgs = broker.messages
            for m in msgs[self._mqtt_n:]:
                self.emit({"t": "mqtt", "vt": round(m["at_s"], 3), "client": m["client"], "topic": m["topic"],
                           "payload": m["payload"],
                           "retain": bool(m.get("retain"))})
            self._mqtt_n = len(msgs)
        stub = r.services.get("http")
        if stub:   # requests the device made to the stub
            with stub.lock:
                reqs = stub.requests[self._stub_n:]
                self._stub_n = len(stub.requests)
            for q in reqs:
                self.emit({"t": "http", "vt": round(q["at_s"], 3), "kind": "served", "method": q["method"],
                           "path": q["path"], "status": q["status"], **({"body": q["body"]} if q["body"] else {})})
        ble = r.services.get("ble")
        if ble:   # what the controller model saw: advertising, connected, ready, notify, disconnected
            evs = ble.events
            for e in evs[self._ble_n:]:
                self.emit({"t": "ble", "vt": e["at_s"], **{k: v for k, v in e.items() if k != "at_s"}})
            self._ble_n = len(evs)
        for name in ("can", "modbus", "gps", "modem"):   # bus traffic: CAN frames, Modbus requests, NMEA lines, AT
            svc = r.services.get(name)
            if svc:
                with svc.lock:
                    log = (svc.frames if name == "can" else svc.events)[self._bus_n[name]:]
                    self._bus_n[name] += len(log)
                if name == "modem":   # what the module did and reported; the AT lines stay in the run's report
                    log = [e for e in log if e["kind"] != "cmd"]
                for e in log:
                    self.emit({"t": name, "vt": e["at_s"], **{k: v for k, v in e.items() if k != "at_s"}})
        if lora := r.services.get("lora"):   # packets either way; "lost" says why nobody heard one
            for e in lora.packets[self._bus_n["lora"]:]:
                self._bus_n["lora"] += 1
                gone = e.get("lost") or (e.get("packet") or {}).get("lost")
                self.emit({"t": "lora", "vt": e["at_s"], **{k: v for k, v in e.items() if k not in ("at_s", "packet")}, **({"lost": gone} if gone else {})})
        if r.vt >= self._setup_at:   # it reads the engine's log: once a second is enough
            self._setup_at, self._setup = r.vt + 1.0, ["chip setup: " + n for n in r.setup_notes()] + r.unselected()
        for text in [*r.clock_notes(), *r.timing_notes(), *self._setup]:   # what the app gets wrong on a bus: once each
            key = "flash" if text.startswith("the firmware erases") else text   # its numbers change all the time
            if key not in self._notes:
                self._notes.add(key)
                self.emit({"t": "note", "vt": vt, "text": text})
        if self._capture and r.vt >= self._capture["t1"] - 1e-9:
            self._send_capture()
        by_pin = {}
        new_events = self._driven_events(r, r.pin_events[self._pin_n:])
        for pin, level, at, prev in new_events:
            # a steady level after a PWM summary ends the PWM even when the traced level did not change
            if prev is None or prev != level or (pin in self._pwm_sent and pin not in by_pin):
                by_pin.setdefault(pin, []).append((level, at))
        self._pin_n = len(r.pin_events)
        lag = getattr(r.engine, "EDGE_LAG_S", 0.0)
        self._silent_pwms(by_pin, r.vt - lag)
        steps = sorted((at, pin, level) for pin, edges in by_pin.items() if pin in self._step_pin
                       for level, at in edges)   # stepper inputs: every edge, in time order across its pins
        for at, pin, level in steps:
            name, role = self._step_pin[pin]
            self._steppers[name].edge(at, role, level)
        for pin, level, at, prev in new_events:   # 74HC595: in the engine's own order (SER before its SRCLK edge
            if pin in self._sr_pin and prev != level:   # even at the same timestamp), not sorted by pin
                name, role = self._sr_pin[pin]
                self._shiftregs[name].edge(at, role, level)
            if pin in self._mux_pin and prev != level:
                name, role = self._mux_pin[pin]
                self._muxes[name].edge(at, role, level)
            if pin in self._tm_pin and prev != level:
                name, role = self._tm_pin[pin]
                self._tm1637[name].edge(at, role, level)
        by_hand = {pin for srv in getattr(r, "spi_buses", {}).values() for pin in (srv.wires or {}).values()} | {pin for w in getattr(r, "i2c_wires", []) for pin in w.pins.values()}   # its clock looks like an LED strip's data
        for pin, edges in by_pin.items():   # stepper pins too: the page traces them (a STEP train reads as PWM)
            if len(edges) > EDGES_AS_PWM and pin not in by_hand and is_ws2812(edges):
                frame = ws2812_frame(edges)
                leds = r._ws2812_leds(frame) if frame else None
                if leds and self._leds.get(pin) != leds:
                    self._leds[pin] = leds
                    self.emit({"t": "ws2812", "vt": vt, "pin": pin, "leds": leds})
                continue
            p = pwm_of(edges) if len(edges) > EDGES_AS_PWM else None
            if p and pwm_ended(edges, p[1], r.vt - lag):
                p, edges = None, edges[-1:]
            elif p:   # it may have stopped just before the slice's end: the next slices decide
                self._pwm_open[pin] = (edges[-1], p[1])
            if p:
                if self._pwm_sent.get(pin) != p:   # only when duty or frequency changed
                    self._pwm_sent[pin] = p
                    self.emit({"t": "pwm", "vt": vt, "pin": pin, "duty_pct": p[0], "hz": p[1], "level": edges[-1][0]})
                    self._part_state(pin, vt, pwm=p)
            else:
                self._pwm_sent.pop(pin, None)
                for level, at in edges:
                    self.emit({"t": "pin", "vt": round(at, 6), "pin": pin, "level": level})
                self._part_state(pin, round(edges[-1][1], 6), level=edges[-1][0])
        for pin, duty, hz, at in r.pwm_events[self._pwm_n:]:
            if self._pwm_sent.get(pin) == (duty, hz):   # the firmware wrote the same duty again
                continue
            self._pwm_sent[pin] = (duty, hz)
            self.emit({"t": "pwm", "vt": round(at, 6), "pin": pin, "duty_pct": duty, "hz": hz, "level": 1})
            self._part_state(pin, round(at, 6), pwm=(duty, hz))
        self._pwm_n = len(r.pwm_events)
        last_mv = {}
        for pin, mv, at in r.dac_events[self._dac_n:]:
            last_mv[pin] = (mv, at)
        self._dac_n = len(r.dac_events)
        if self._motors:
            self._motor_states(vt)
        if self._seg_level:
            from .panel import sevenseg_state
            for name, levels in self._seg_level.items():
                st = sevenseg_state(self._panel[name], levels)
                if self._seg_sent.get(name) != st:
                    self._seg_sent[name] = st
                    self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        for name, sr in self._shiftregs.items():   # the outputs, when a latch changed them
            st = sr.state()
            key = {k: v for k, v in st.items() if k not in ("clocks", "latches")}
            if self._sr_sent.get(name) != key:
                self._sr_sent[name] = key
                self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        if self._via:   # parts on expander pins: from the chip models' registers (the firmware writes them over I2C)
            from . import expanders
            from .gpioparts import TYPES, from_pin, from_pwm
            for name, g in self._via.items():
                if TYPES[g["type"]]["dir"] != "out":
                    continue
                v, m = g["via"], r.models[g["via"]["part"]]
                if v["model"] == "pca9685":
                    duty, hz = expanders.pwm(m, v["pin"])
                    st = from_pwm(g, duty, hz)
                else:
                    lv = expanders.level(m, v["model"], v["pin"])
                    st = {"on": False, "driven": False} if lv is None else {**from_pin(g, lv), "driven": True}
                if self._via_sent.get(name) != st:
                    self._via_sent[name] = st
                    self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        for name, mx in self._muxes.items():   # when a digit shows something else (the refresh rate rides along)
            st = mx.state()
            key = st["text"]
            if self._mux_sent.get(name) != key:
                self._mux_sent[name] = key
                self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        for name, tm in self._tm1637.items():   # when a frame changed what the display shows
            st = tm.state()
            key = {k: v for k, v in st.items() if k not in ("frames", "bad_frames")}
            if self._tm_sent.get(name) != key:
                self._tm_sent[name] = key
                self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        if self._tach:
            self._schedule_tach(r)
        for name, q in self._enc_queue.items():   # one quadrature transition per slice
            if q:
                a_level, b_level = q.pop(0)
                pins = self.gpio[name]["pins"]
                r.engine.drive(pins["a"], a_level)
                r.engine.drive(pins["b"], b_level)
        for name, room in self._rooms.items():   # temperature: into the sensor model, the state to the page
            if r.vt > self._room_t[name]:
                room.step(r.vt - self._room_t[name])
                self._room_t[name] = r.vt
            if name not in self._room_sensor:   # the models exist once the engine runs
                self._room_sensor[name] = self._find_room_sensor(name, room)
            sensor = self._room_sensor[name]
            if sensor is None:
                continue
            if abs(room.temp - self._room_set.get(name, -1e9)) >= 0.01:
                self._room_set[name] = room.temp
                r.parts[sensor].set_input("temperature_c", round(room.temp, 2))
            st = room.state()
            last = self._room_sent.get(name)
            if last is None or (st != last[1] and vt - last[0] >= 0.25):
                self._room_sent[name] = (vt, st)
                self.emit({"t": "part", "vt": vt, "name": name, "state": dict(st, sensor=sensor)})
                self.emit({"t": "input", "vt": vt, "part": sensor, "input": "temperature_c",   # the sensor's slider
                           "value": round(room.temp, 2), "by": name})
        for name, tank in self._tanks.items():   # level: the transmitter's voltage to the ADC pin, the state to the page
            if r.vt > self._tank_t[name]:
                tank.step(r.vt - self._tank_t[name])
                self._tank_t[name] = r.vt
            v = tank.volts()
            if abs(v - self._tank_v.get(name, -1)) >= 0.005:
                self._tank_v[name] = v
                self.world(self.gpio[name]["pins"]["level"], "analog", self.gpio[name]["pins"]["level"], v)
            st = tank.state()
            last = self._tank_sent.get(name)
            if last is None or (st != last[1] and vt - last[0] >= 0.1):
                self._tank_sent[name] = (vt, st)
                self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        for name, s in self._steppers.items():   # position when it moved (at most 10 a second) or lost a step
            s.run_to(r.vt)
            st = s.state(r.vt)
            last = self._stepper_sent.get(name)
            if last is None or (st != last[1] and (vt - last[0] >= 0.1 or st["rpm"] == 0 or st["lost"] != last[1]["lost"])):
                self._stepper_sent[name] = (vt, st)
                self.emit({"t": "part", "vt": vt, "name": name, "state": st})
        for pin, (mv, at) in last_mv.items():
            self.emit({"t": "dac", "vt": round(at, 6), "pin": pin, "mv": mv})
        for name, m in r.models.items():
            if hasattr(m, "rgb_rows"):   # colour TFT: a PNG when the picture changed, at most 5 a second
                if vt - self._tft_at.get(name, -1.0) < 0.2 or self._tft_writes.get(name) == (m.writes, m.on, m.sleep):
                    continue
                with r.parts[name].lock:
                    self._tft_writes[name] = (m.writes, m.on, m.sleep)
                    png = m.png_bytes()
                self._tft_at[name] = vt
                self.emit({"t": "tft", "vt": vt, "part": name, "width": m.w, "height": m.mux, "on": bool(m.on and not m.sleep),
                           "png": base64.b64encode(png).decode()})
                continue
            if hasattr(m, "rows") and hasattr(m, "backlight"):   # character LCD: its text, not pixels
                with r.parts[name].lock:
                    lcd = {"rows": m.rows(), "on": bool(m.on), "backlight": m.backlight,
                           "cursor": [m.ac >= 0x40, m.ac & 0x3F] if m.cursor else None}
                key = repr(lcd)
                if self._screens.get(name) != key:
                    self._screens[name] = key
                    self.emit(dict(lcd, t="lcd", vt=vt, part=name))
                continue
            if hasattr(m, "pixels"):
                with r.parts[name].lock:
                    rows = m.pixels()
                key = hashlib.sha1(repr(rows).encode()).hexdigest()
                if self._screens.get(name) != key:
                    self._screens[name] = key
                    self.emit({"t": "display", "vt": vt, "part": name, "width": m.w, "height": len(rows),
                               "on": bool(m.on), "rows": pack_rows(rows)})
        if self._probes:
            self._meters(self._probe_t0, r.vt)
        self._probe_t0 = r.vt
        self.emit({"t": "tick", "vt": vt, "lag_s": round(r.rt_lag, 3)})
