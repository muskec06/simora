# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Live sessions (S3-02): firmware on a simulated board in real time, streamed as state events.

A session is a scenario file without steps (board, firmware, parts); its run advances in short slices with
virtual time paced to the wall clock (S3-01: a paused engine between slices costs no CPU). After every slice
the session sends what changed, and before the next slice it applies what the user did. The message format
is in docs/live-protocol.md; every message sent is also written to session.jsonl, so a recorded session can
be replayed (the visual renderer is built against recordings, S3-04).
"""
import base64
import hashlib
import json
import os
import queue
import socket
import threading
import time
from pathlib import Path

from .runner import Run

FAULT_STOP = int(os.environ.get("SIMORA_FAULT_STOP", "1000"))   # unmapped accesses before the session stops
SLICE_S = 0.05        # one slice per message batch: 20 batches a second, an input waits at most this long
EDGES_AS_PWM = 8      # more edges than this on a pin in one slice: send its duty and frequency, not each edge
PROTOCOL = 1


def pwm_of(edges: list):
    """(duty %, Hz) from (level, at_s) edges of one pin in time order, from the last full period; or None."""
    rises = [i for i, (lv, _) in enumerate(edges) if lv == 1]
    for a, b in zip(reversed(rises[:-1]), reversed(rises[1:])):
        falls = [at for lv, at in edges[a + 1:b] if lv == 0]
        period = edges[b][1] - edges[a][1]
        if falls and period > 0:
            return round(100.0 * (falls[0] - edges[a][1]) / period, 2), round(1.0 / period, 2)
        break
    return None


def is_ws2812(edges: list) -> bool:
    """A WS2812 data stream: every high pulse is shorter than 2 us (bits are 0.3 to 0.9 us high)."""
    highs = [b[1] - a[1] for a, b in zip(edges, edges[1:]) if a[0] == 1 and b[0] == 0]
    return len(highs) >= 8 and max(highs) < 2e-6


def ws2812_frame(edges: list):
    """The last complete WS2812 frame in one slice's (level, at_s) edges: bytes as sent (GRB), or None. As
    Run._ws2812, but a slice's stream counts as ended when its last edge falls: QEMU's edge times can run a
    little past the slice end, so the "line low for 50 us" test against virtual time would drop it."""
    frames, bits, rise, last = [], [], None, None
    for lv, at in edges:
        if lv == 1:
            if last is not None and at - last >= 50e-6 and bits:
                frames.append(bits)
                bits = []
            rise = at
        elif rise is not None:
            bits.append(1 if at - rise > 0.55e-6 else 0)
            last, rise = at, None
    if bits and rise is None:
        frames.append(bits)
    for f in reversed(frames):
        if len(f) % 8 == 0:
            return bytes(int("".join(map(str, f[i:i + 8])), 2) for i in range(0, len(f), 8))
    return None


def pack_rows(rows: list) -> str:
    """Rows of 0/1 pixels packed MSB first per row (each row padded to whole bytes), base64."""
    out = bytearray()
    for row in rows:
        for i in range(0, len(row), 8):
            b = 0
            for j, v in enumerate(row[i:i + 8]):
                b |= (1 if v else 0) << (7 - j)
            out.append(b)
    return base64.b64encode(bytes(out)).decode()


def unpack_rows(data: str, width: int, height: int) -> list:
    raw, stride = base64.b64decode(data), (width + 7) // 8
    return [[raw[y * stride + x // 8] >> (7 - x % 8) & 1 for x in range(width)] for y in range(height)]


CAPTURE_MIN_S, CAPTURE_MAX_S = 0.001, 2.0   # a capture window (virtual seconds)
MAX_PROBES = 4   # voltmeter probes at once (S3-09a)
CAPTURE_MAX_EDGES = 50000                  # per pin: a 25 kHz signal for a whole 2 s window


BOUNCE = (0.0, 0.08, 0.2, 0.35, 0.55, 0.78, 1.0)   # fractions of the bounce time at which the contact flips


def bounce_steps(level: int, seconds: float) -> list:
    """A switch's contact bounce: the new level, then back and forth, settling on it after `seconds`. Contact
    bounce depends on the switch (no datasheet figure here): the caller picks the time, the pattern is fixed."""
    return [(f * seconds, level if k % 2 == 0 else 1 - level) for k, f in enumerate(BOUNCE)]


class LiveSession:
    def __init__(self, spec: Path, out: Path, watch=(), slice_s: float = SLICE_S, exe: str | None = None):
        self.run = Run(spec, out, exe)
        self.run.realtime = True
        self.hibernate_s = None   # paused this long (s): the engine goes to disk (Renode), the server sets it
        self.hibernated = False
        if self.run.board.get("engine") == "qemu":
            self.run.board.setdefault("pwm_summary", True)   # duty and period, not every edge
        from . import gpioparts
        self.gpio = {g["name"]: g for g in self.run.board.get("gpio_parts", [])}
        for g in self.gpio.values():
            why = gpioparts.check(g)
            if why:
                raise ValueError(why)
        self._via = {g["name"]: g for g in self.gpio.values() if g.get("via")}   # on an expander pin (expanders.py)
        self._via_sent = {}
        self._gpio_out = {g["pin"]: g for g in self.gpio.values()
                          if gpioparts.TYPES[g["type"]]["dir"] == "out" and g["type"] != "motor" and not g.get("via")}
        from .motors import Motor
        self._motors = {g["name"]: Motor(gpioparts.params(g)) for g in self.gpio.values() if g["type"] == "motor"}
        self._motor_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "motor"
                           for role, pin in g["pins"].items()}
        for g in self.gpio.values():   # a fan: a one-pin motor (motors.drive "fan"); fan4 adds a tach pin
            if g["type"] in ("fan", "fan4"):
                self._motors[g["name"]] = Motor(dict(gpioparts.params(g), driver="fan"))
                self._motor_pin[g["pins"]["pwm"] if g["type"] == "fan4" else g["pin"]] = (g["name"], "pwm")
        self._gpio_out = {p: g for p, g in self._gpio_out.items() if g["type"] not in ("fan", "fan4")}
        self._motor_high = {n: {} for n in self._motors}   # role -> fraction of time high (level or duty)
        self._motor_t = {n: 0.0 for n in self._motors}      # virtual time each motor's model has reached
        self._motor_sent = {}
        from .steppers import Stepper
        self._steppers = {g["name"]: Stepper(g.get("params") or {}) for g in self.gpio.values() if g["type"] == "stepper"}
        self._step_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "stepper"
                          for role, pin in g["pins"].items()}
        self._stepper_sent = {}
        from .shiftreg import ShiftReg   # 74HC595 (S3-09c): decoded from its three pins' edges in time order
        self._shiftregs = {g["name"]: ShiftReg(g.get("params")) for g in self.gpio.values() if g["type"] == "shift595"}
        self._sr_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "shift595"
                        for role, pin in g["pins"].items()}
        self._sr_sent = {}
        from .tm1637 import Tm1637   # TM1637 display: decoded from CLK and DIO in the engine's order, like the 74HC595
        self._tm1637 = {g["name"]: Tm1637(g.get("params")) for g in self.gpio.values() if g["type"] == "tm1637"}
        self._tm_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "tm1637"
                        for role, pin in g["pins"].items()}
        self._tm_sent = {}
        from .shiftreg import ShiftIn   # 74HC165: the switches the user set; the engine shifts them out
        self._shiftins = {g["name"]: ShiftIn(g.get("params")) for g in self.gpio.values() if g["type"] == "shift165"}
        from .amux import Amux   # analog multiplexer: the channel voltages the user set; the engine switches SIG
        self._amuxes = {g["name"]: Amux(g["type"]) for g in self.gpio.values() if g["type"] in ("amux16", "amux8")}
        from .muxdisplay import MuxDisplay   # multiplexed 4-digit display: decoded from its 12 pins in engine order
        self._muxes = {g["name"]: MuxDisplay(g.get("params")) for g in self.gpio.values() if g["type"] == "sevenseg4"}
        self._mux_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "sevenseg4"
                         for role, pin in g["pins"].items()}
        self._mux_sent = {}
        from .keypad import Keypad   # key matrix: the keys the user holds; the engine joins rows and columns
        self._keypads = {g["name"]: Keypad(g.get("params")) for g in self.gpio.values() if g["type"] == "keypad"}
        from .scenes import Tank
        self._tanks = {g["name"]: Tank(g.get("params") or {}) for g in self.gpio.values() if g["type"] == "tank"}
        self._tank_pin = {g["pins"]["pump"]: g["name"] for g in self.gpio.values() if g["type"] == "tank"}
        self._tank_t = {n: 0.0 for n in self._tanks}
        self._tank_v, self._tank_sent = {}, {}
        from .scenes import Room
        self._rooms = {g["name"]: Room(g.get("params") or {}) for g in self.gpio.values() if g["type"] == "room"}
        self._room_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "room"
                          for role, pin in g["pins"].items()}
        self._room_t = {n: 0.0 for n in self._rooms}
        self._room_sensor, self._room_sent, self._room_set = {}, {}, {}
        from . import panel
        self._panel = {g["name"]: panel.params(g["type"], g.get("params")) for g in self.gpio.values()
                       if g["type"] in panel.KINDS}
        self._seg_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "sevenseg"
                         for role, pin in g["pins"].items()}
        self._seg_level = {n: {} for n, g in self.gpio.items() if g["type"] == "sevenseg"}
        self._seg_sent = {}
        self._enc_queue = {n: [] for n, g in self.gpio.items() if g["type"] == "encoder"}   # (A, B) per slice
        self._enc_at = {}   # encoder: virtual time its last scheduled transition lands (timed-input engines)
        self._tach = {g["name"]: {"pin": g["pins"]["tach"], "next": None, "level": 1}
                      for g in self.gpio.values() if g["type"] == "fan4"}
        self._tach_warned = False
        self._panel_in = {n: {} for n in self._panel}   # the user's last values, for the page
        self._gpio_out = {p: g for p, g in self._gpio_out.items() if g["type"] not in ("stepper", "tank", "room", "sevenseg", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8")}
        watch = list(watch) + list(self._gpio_out) + list(self._motor_pin) + list(self._step_pin) + list(self._tank_pin) + list(self._room_pin) + list(self._seg_pin) + list(self._sr_pin) + list(self._tm_pin) + list(self._mux_pin)
        self.run.watch = list(dict.fromkeys(list(self.run.watch) + list(watch)))
        self.run.uses_pins = self.run.uses_pins or bool(self.run.watch) or bool(self.gpio)
        self.slice = slice_s
        self.out = out
        self.inputs = queue.Queue()
        self.listeners = []          # callables taking one message (dict); called from the session thread
        self.stop_event = threading.Event()
        self.running = threading.Event()   # cleared: paused (the engine stays stopped between slices, no CPU)
        self.running.set()
        self._rec = None
        for name, g in self.gpio.items():   # joystick centred, switches released, encoder idle (pull-ups: high)
            if g["type"] == "joystick":
                for axis in ("x", "y"):
                    self.inputs.put(("analog", g["pins"][axis], panel.joystick_volts(self._panel[name], 0)))
            if g["type"] in ("joystick", "encoder"):
                for role in ("a", "b", "sw") if g["type"] == "encoder" else ("sw",):
                    self.inputs.put(("drive", g["pins"][role], 1))
            if g["type"] == "fan4":   # the tach line's pull-up: high while the fan stands
                self.inputs.put(("drive", g["pins"]["tach"], 1))
        for name, tank in self._tanks.items():   # the level transmitter's voltage before the firmware starts
            self.inputs.put(("analog", self.gpio[name]["pins"]["level"], tank.volts()))
            self._tank_v[name] = tank.volts()
        for g in self.gpio.values():   # input parts start at their idle level (a pull-up button reads high)
            if g["type"] in gpioparts.IDLE:
                self.inputs.put(("part", g["name"], float((g.get("params") or {}).get("initial", gpioparts.IDLE[g["type"]]))))
        self._uart_n = self._pin_n = self._mqtt_n = self._ble_n = self._stub_n = 0
        self._bus_n = {"can": 0, "modbus": 0, "gps": 0, "modem": 0}   # industrial services' log positions
        self._capture = None   # a running logic-analyzer capture (capture())
        self._probes = {}   # pin -> last meter reading sent (probe(); simora/probe.py)
        self._probe_t0 = 0.0   # start of the slice the meters average over
        self._probe_pn, self._probe_lv = 0, {}   # pin_events read for the meters, each probed pin's level
        self._screens = {}
        self._tft_at, self._tft_writes = {}, {}
        self._dac_n = 0
        self._pwm_sent = {}
        self._pwm_n = 0
        self._leds = {}          # pin -> last WS2812 colours sent
        self._slice_t0 = 0.0
        self.error = None

    # --- messages ---
    def emit(self, msg: dict):
        line = json.dumps(msg, separators=(",", ":"))
        if self._rec:
            self._rec.write(line + "\n")
        for f in list(self.listeners):
            f(msg)

    def hello(self) -> dict:
        r = self.run
        parts = []
        for p in r.board.get("parts", []):
            spec = r.models[p["name"]].spec
            parts.append({"name": p["name"], "model": p["model"], "bus": p.get("bus"),
                          "inputs": spec.get("inputs", {}), "values": r.models[p["name"]].current_inputs(),
                          "fidelity": spec.get("fidelity")})
        return {"t": "hello", "protocol": PROTOCOL, "engine": r.engine.name, "board": r.board.get("name"),
                "vdd": self.vdd,
                "platform": r.board.get("platform") or r.board.get("machine"), "slice_s": self.slice,
                "watch": r.watch, "parts": parts, "gpio_parts": [self._gpio_hello(g) for g in self.gpio.values()],
                "services": sorted(r.services), "served": sorted(getattr(r, "served", {}) or {}),
                "served_on": {str(k): v for k, v in (getattr(r, "served", {}) or {}).items()},   # device -> host port
                **({"modbus_devices": sorted(r.services["modbus"].devices)} if "modbus" in r.services else {})}

    @staticmethod
    def _gpio_hello(g: dict) -> dict:
        from .gpioparts import TYPES, params
        where = f"{g['via']['part']}.{g['via']['pin']}" if g.get("via") else None
        return {"name": g["name"], "type": g["type"], "pin": g.get("pin") or where, **({"pins": g["pins"]} if g.get("pins") else {}),
                "dir": TYPES[g["type"]]["dir"],
                "input": TYPES[g["type"]].get("input"), "params": params(g)}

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
        square wave on the TACH pin, placed in virtual time ahead of the engine. Engines without timed inputs
        (Renode) get no pulses: the line rests high and the session says so once."""
        if not getattr(r.engine, "schedules_inputs", False):
            if self._tach and not self._tach_warned:
                self._tach_warned = True
                self.emit({"t": "error", "vt": round(r.vt, 3), "error": "fan tachometer pulses need an ESP32 board "
                           "(QEMU places them in virtual time); here the TACH pin stays high"})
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

    def _motor_input(self, pin: str, at: float, level=None, pwm=None):
        """A motor driver input changed at virtual time `at`: run the motor up to then, then the new drive."""
        name, role = self._motor_pin[pin]
        m = self._motors[name]
        if at > self._motor_t[name]:
            m.step(at - self._motor_t[name])
            self._motor_t[name] = at
        self._motor_high[name][role] = pwm[0] / 100 if pwm else float(level or 0)
        m.set_drive(self._motor_high[name])

    def _motor_states(self, vt: float):
        """Run every motor to vt; send its state when the mode changed, the speed moved by a whole rpm, or it
        turns (the angle, at most every 0.1 s of virtual time)."""
        for name, m in self._motors.items():
            if vt > self._motor_t[name]:
                m.step(vt - self._motor_t[name])
                self._motor_t[name] = vt
            s = m.state()
            last = self._motor_sent.get(name)
            if (last is None or last[1]["mode"] != s["mode"] or abs(last[1]["rpm"] - s["rpm"]) >= 1
                    or (s["rpm"] and vt - last[0] >= 0.1) or last[1]["load"] != s["load"]):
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

    # --- inputs (any thread) ---
    def set(self, part: str, name: str, value: float):
        self.inputs.put(("set", part, name, float(value)))

    def drive(self, pin: str, level: int):
        self.inputs.put(("drive", pin, 1 if level else 0))

    def analog(self, pin: str, volts: float):
        self.inputs.put(("analog", pin, float(volts)))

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

    def stop(self):
        self.stop_event.set()
        self.running.set()

    def pause(self):
        self.inputs.put(("pause",))

    def resume(self):
        self.inputs.put(("resume",))
        self.running.set()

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

    def _check_faults(self):
        """Stops the session once the firmware has accessed unmapped memory FAULT_STOP times. On the chip the
        first such access is a bus fault (HardFault on Cortex-M) and the program stops; the simulator only logs
        a warning per access, and a firmware stuck in that loop ran about 100 times slower than real time,
        stalling eval runs for their whole timeout."""
        f = getattr(getattr(self.run, "engine", None), "bus_faults", None)
        f = f() if f else None
        if f and f["count"] >= FAULT_STOP:
            a = f["first"]
            raise RuntimeError(f"the firmware accessed memory where the board has nothing {f['count']} times "
                               f"({a['access']} at {a['address']}, pc {a['pc']}): on the chip this is a bus fault "
                               "(HardFault) and the program stops. Look for a bad pointer or an index past an array.")

    @property
    def vdd(self) -> float:
        """The board's I/O supply in volts (board key `vdd`, 3.3 V on every board so far)."""
        return float(self.run.board.get("vdd", 3.3))

    def probe(self, pin: str, on: bool = True):
        """Voltmeter on a pin (S3-09a): after every slice a `meter` message with what the pin read over it,
        sent when the reading changes; `on: false` takes the probe away."""
        self.inputs.put(("probe", str(pin), bool(on)))

    def _meters(self, t0: float, t1: float):
        from .probe import meter
        r = self.run
        new = r.pin_events[self._probe_pn:]   # only this slice's edges: pin_events grows all session
        self._probe_pn = len(r.pin_events)
        for pin, last in list(self._probes.items()):
            m = meter(pin, t0, t1, self.vdd, analog=getattr(r.engine, "analog_events", ()), dac=r.dac_events,
                      pwm=r.pwm_events, edges=new, level=self._probe_lv.get(pin))
            for p, lv, at, prev in new:
                if p == pin:
                    self._probe_lv[pin] = lv
            m = m or {"pin": pin, "kind": None}
            key = {k: v for k, v in m.items()}
            if key != last:
                self._probes[pin] = key
                self.emit({"t": "meter", "vt": round(t1, 3), **m})

    def capture(self, seconds: float, pins=None):
        """Logic analyzer: every edge of the watched pins (or `pins` of them) for the next `seconds` of
        virtual time, sent at once as a `capture` message; the slice stream still coalesces as usual."""
        seconds = float(seconds)
        if not CAPTURE_MIN_S <= seconds <= CAPTURE_MAX_S:
            raise ValueError(f"capture: {seconds} s, allowed {CAPTURE_MIN_S} to {CAPTURE_MAX_S} s")
        self.inputs.put(("capture", seconds, list(pins) if pins else None))

    def _apply_inputs(self):
        r = self.run
        while True:
            try:
                kind, *a = self.inputs.get_nowait()
            except queue.Empty:
                return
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
                    self.emit({"t": "input", "vt": round(r.vt, 3), "part": part, "input": name, "value": value})
                elif kind == "drive":
                    r.engine.drive(a[0], a[1])
                    self.emit({"t": "drive", "vt": round(r.vt, 3), "pin": a[0], "level": a[1]})
                elif kind == "analog":
                    r.engine.analog(a[0], a[1])
                    self.emit({"t": "analog", "vt": round(r.vt, 3), "pin": a[0], "volts": a[1]})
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
                        r.engine.arm_keypad(r._kp_slot[g["name"]], [pins[k] for k in sorted(pins) if k.startswith("r")],
                                            [pins[k] for k in sorted(pins) if k.startswith("c")], kp.mask())
                        self.emit({"t": "part", "vt": round(r.vt, 3), "name": g["name"], "state": kp.state()})
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": what})
                        continue
                    if g["type"] in ("amux16", "amux8"):   # a channel's voltage (or all of them)
                        am = self._amuxes[g["name"]]
                        am.set(what, a[1])
                        pins = g["pins"]
                        r.engine.arm_amux(r._am_slot[g["name"]], [pins[k] for k in am.sel_roles()], pins["sig"], am.volts)
                        self.emit({"t": "part", "vt": round(r.vt, 3), "name": g["name"], "state": am.state()})
                        self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1], "what": what})
                        continue
                    if g["type"] == "shift165":   # a switch A..H closed (1) or open, or all of them as "byte"
                        sr = self._shiftins[g["name"]]
                        sr.set(what or "byte", a[1])
                        pins = g["pins"]
                        r.engine.arm_shift165(pins["sh_ld"], pins["clk"], pins["qh"], sr.data())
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
                            r.engine.drive(g["pins"]["sw"], 0 if a[1] else 1)
                        elif what == "turn" and getattr(r.engine, "schedules_inputs", False):
                            # QEMU: every transition at its own virtual time, 2 ms apart (a brisk hand)
                            self._enc_at[g["name"]] = self._schedule_turn(r, g, int(a[1]), self._enc_at.get(g["name"], 0))
                        elif what == "turn":
                            self._enc_queue[g["name"]] += panel.encoder_steps(int(a[1]))
                        else:
                            r.engine.analog(g["pins"][what], panel.joystick_volts(self._panel[g["name"]], a[1]))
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
                    getattr(r.engine, how)(g["pin"], v)
                    self.emit({"t": "part_input", "vt": round(r.vt, 3), "name": g["name"], "value": a[1],
                               how: v})
            except Exception as ex:   # a bad input is the client's mistake: report it, keep running
                self.emit({"t": "error", "vt": round(r.vt, 3), "input": [kind, *a], "error": str(ex)})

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
        analog = volt_steps(getattr(r.engine, "analog_events", ()))
        dac = volt_steps([(p, mv / 1000, at) for p, mv, at in r.dac_events])
        self.emit({"t": "capture", "vt": round(r.vt, 3), "t0": round(c["t0"], 9), "t1": round(c["t1"], 9),
                   "pins": c["pins"], "start": c["start"], "edges": edges, "truncated": cut, "vdd": self.vdd,
                   **({"analog": analog} if analog else {}), **({"dac": dac} if dac else {}),
                   **({"summarized": summarized} if summarized else {})})

    # --- state after a slice ---
    def _changes(self):
        r = self.run
        vt = round(r.vt, 3)
        for t, line in r.uart[self._uart_n:]:
            self.emit({"t": "uart", "vt": t, "line": line})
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
        if self._capture and r.vt >= self._capture["t1"] - 1e-9:
            self._send_capture()
        by_pin = {}
        new_events = r.pin_events[self._pin_n:]
        for pin, level, at, prev in new_events:
            # a steady level after a PWM summary ends the PWM even when the traced level did not change
            if prev is None or prev != level or (pin in self._pwm_sent and pin not in by_pin):
                by_pin.setdefault(pin, []).append((level, at))
        self._pin_n = len(r.pin_events)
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
        for pin, edges in by_pin.items():   # stepper pins too: the page traces them (a STEP train reads as PWM)
            if len(edges) > EDGES_AS_PWM and is_ws2812(edges):
                frame = ws2812_frame(edges)
                leds = r._ws2812_leds(frame) if frame else None
                if leds and self._leds.get(pin) != leds:
                    self._leds[pin] = leds
                    self.emit({"t": "ws2812", "vt": vt, "pin": pin, "leds": leds})
                continue
            p = pwm_of(edges) if len(edges) > EDGES_AS_PWM else None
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
                r.engine.analog(self.gpio[name]["pins"]["level"], v)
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

    # --- the session ---
    def run_forever(self, max_s: float | None = None, record: bool = True):
        """Runs until stop() or max_s of virtual time; blocks. Errors end the session with an "end" message."""
        r = self.run
        self._rec = open(self.out / "session.jsonl", "w") if record else None
        wall = time.time()
        try:
            r.start()
            self.emit(self.hello())
            self._changes()
            while not self.stop_event.is_set() and (max_s is None or r.vt < max_s - 1e-9):
                self._apply_inputs()
                if not self.running.is_set():
                    if self.hibernate_s is not None and not self.hibernated and r.can_hibernate():
                        if not self.running.wait(self.hibernate_s):   # paused that long: the engine to disk
                            t = time.time()
                            r.hibernate(self.out / "hibernate.save")
                            self.hibernated = True
                            self.emit({"t": "hibernated", "vt": round(r.vt, 3), "save_s": round(time.time() - t, 2)})
                        continue
                    self.running.wait()
                    continue
                if self.hibernated:   # resumed: a new engine from the snapshot
                    t = time.time()
                    r.wake(self.out / "hibernate.save")
                    self.hibernated = False
                    self.emit({"t": "woken", "vt": round(r.vt, 3), "load_s": round(time.time() - t, 2)})
                self._slice_t0 = r.vt
                r.advance(self.slice)
                self._changes()
                self._check_faults()
            reason = "stopped" if self.stop_event.is_set() else "time"
        except Exception as ex:
            self.error = str(ex)
            reason = "error"
        finally:
            from .engines.cpu import tree_cpu_s
            alive = hasattr(r, "engine") and not self.hibernated
            cpu = tree_cpu_s(r.engine.proc.pid) if alive else None
            if alive:
                r.engine.close()
            for x in list(r.parts.values()) + list(r.spi_buses.values()) + list(r.services.values()):
                x.close()
            if getattr(r, "udp_net", None):
                r.udp_net.close()
            end = {"t": "end", "vt": round(r.vt, 3), "reason": reason, "wall_s": round(time.time() - wall, 2),
                   "engine_cpu_s": cpu, "lag_max_s": round(r.rt_lag, 3)}
            if self.error:
                end["error"] = self.error
            self.emit(end)
            if self._rec:
                self._rec.close()
        return end
