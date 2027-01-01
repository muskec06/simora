# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Live sessions (S3-02): firmware on a simulated board in real time, streamed as state events.

A session is a scenario file without steps (board, firmware, parts); its run advances in short slices with
virtual time paced to the wall clock (S3-01: a paused engine between slices costs no CPU). After every slice
the session sends what changed, and before the next slice it applies what the user did. The message format
is in docs/live-protocol.md; every message sent is also written to session.jsonl, so a recorded session can
be replayed (the visual renderer is built against recordings, S3-04).
"""
import json
import queue
import threading
import time
from pathlib import Path
from .runner import Run
from .livebattery import LiveBattery
from .livecoverage import LiveCoverage
from .livememory import LiveMemory
from .livefeed import LiveFeed
from .faults import holds
from .keptinputs import LiveKept
from .liveinput import LiveInputs
from .livepower import LivePower
from .livesignal import BOUNCE, CAPTURE_MAX_EDGES, CAPTURE_MIN_S, CAPTURE_MAX_S, EDGES_AS_PWM, FAULT_STOP, MAX_PROBES, PROTOCOL, SLICE_S, bounce_steps, is_ws2812, pack_rows, pwm_of, unpack_rows, ws2812_frame  # noqa: F401 (public names of this module)
from .livestate import LiveChanges
from .liveupdate import LiveUpdate


class LiveSession(LiveInputs, LiveKept, LiveFeed, LiveChanges, LivePower, LiveUpdate, LiveBattery, LiveMemory, LiveCoverage):
    def __init__(self, spec: Path, out: Path, watch=(), slice_s: float = SLICE_S, exe: str | None = None):
        self.run = Run(spec, out, exe)
        self.run.realtime = True
        self.hibernate_s = None   # paused this long (s): the engine goes to disk (Renode), the server sets it
        self.hibernated = False
        if self.run.board.get("engine") in ("qemu", "esp-emu"):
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
        self._motor_t = {n: 0.0 for n in self._motors}      # virtual time each motor's model has reached
        from .steppers import Stepper
        self._steppers = {g["name"]: Stepper(g.get("params") or {}) for g in self.gpio.values() if g["type"] == "stepper"}
        self._step_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "stepper"
                          for role, pin in g["pins"].items()}
        self._sr_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "shift595"
                        for role, pin in g["pins"].items()}
        self._tm_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "tm1637"
                        for role, pin in g["pins"].items()}
        from .shiftreg import ShiftIn   # 74HC165: the switches the user set; the engine shifts them out
        self._shiftins = {g["name"]: ShiftIn(g.get("params")) for g in self.gpio.values() if g["type"] == "shift165"}
        from .amux import Amux   # analog multiplexer: the channel voltages the user set; the engine switches SIG
        self._amuxes = {g["name"]: Amux(g["type"]) for g in self.gpio.values() if g["type"] in ("amux16", "amux8")}
        self._mux_pin = {pin: (g["name"], role) for g in self.gpio.values() if g["type"] == "sevenseg4"
                         for role, pin in g["pins"].items()}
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
        self._enc_queue = {n: [] for n, g in self.gpio.items() if g["type"] == "encoder"}   # (A, B) per slice
        self._enc_at = {}   # encoder: virtual time its last scheduled transition lands (timed-input engines)
        self._tach = {g["name"]: {"pin": g["pins"]["tach"], "next": None, "level": 1}
                      for g in self.gpio.values() if g["type"] == "fan4"}
        self._panel_in = {n: {} for n in self._panel}   # the user's last values, for the page
        self._gpio_out = {p: g for p, g in self._gpio_out.items() if g["type"] not in ("stepper", "tank", "room", "sevenseg", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8")}
        watch = list(watch) + list(self._gpio_out) + list(self._motor_pin) + list(self._step_pin) + list(self._tank_pin) + list(self._room_pin) + list(self._seg_pin) + list(self._sr_pin) + list(self._tm_pin) + list(self._mux_pin)
        self.run.watch = list(dict.fromkeys(list(self.run.watch) + list(watch)))
        self.run.uses_pins = self.run.uses_pins or bool(self.run.watch) or bool(self.gpio) or any(holds(p, self.run.board.get("engine")) for p in self.run.board.get("parts", []))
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
        self._bus_n = {"can": 0, "modbus": 0, "gps": 0, "modem": 0, "lora": 0}   # industrial services' log positions
        self._notes = set()    # what was said about the bus clocks (Run.clock_notes)
        self._setup_at, self._setup = 0.0, []   # when the chip's setup is looked at again, and what it lacked
        self._capture = None   # a running logic-analyzer capture (capture())
        self._probes = {}   # pin -> last meter reading sent (probe(); simora/probe.py)
        self._probe_t0 = 0.0   # start of the slice the meters average over
        self._probe_pn = 0   # pin_events read for the meters
        self._screens = {}
        self._tft_at, self._tft_writes = {}, {}
        self._dac_n = 0
        self._pwm_n = 0
        self._world = {}         # what the user holds or set on pins (simora/livepower.py)
        self.stress_result = None
        self._power_up_outputs()
        self._battery_setup()
        self._memory_setup()
        self._slice_t0 = 0.0
        self.error = None

    def _power_up_outputs(self):
        """What the session knows of the board's outputs, as at power-up."""
        from .muxdisplay import MuxDisplay   # multiplexed 4-digit display: decoded from its 12 pins in engine order
        from .shiftreg import ShiftReg   # 74HC595 (S3-09c): decoded from its three pins' edges in time order
        from .tm1637 import Tm1637   # TM1637 display: decoded from CLK and DIO in the engine's order, like the 74HC595

        def chips(kind, make):
            return {g["name"]: make(g.get("params")) for g in self.gpio.values() if g["type"] == kind}
        self._shiftregs, self._tm1637, self._muxes = chips("shift595", ShiftReg), chips("tm1637", Tm1637), chips("sevenseg4", MuxDisplay)
        self._sr_sent, self._tm_sent, self._mux_sent, self._stepper_sent, self._motor_sent, self._seg_sent = {}, {}, {}, {}, {}, {}
        self._seg_level = {n: {} for n, g in self.gpio.items() if g["type"] == "sevenseg"}
        self._motor_high = {n: {} for n in self._motors}   # role -> fraction of time high (level or duty)
        self._pwm_sent, self._pwm_open = {}, {}
        self._floating = {g["pin"] for g in self.gpio.values() if g["type"] in ("led", "relay")
                          and (g.get("params") or {}).get("active") == "low"}
        self._leds = {}          # pin -> last WS2812 colours sent
        self._probe_lv = {}      # each probed pin's level
        self._tank_sent, self._room_sent = {}, {}

    # --- messages ---
    def emit(self, msg: dict):
        line = json.dumps(msg, separators=(",", ":"))
        if self._rec:
            self._rec.write(line + "\n")
        for f in list(self.listeners):
            f(msg)
        if msg["t"] in ("input", "part_input", "analog", "supply"):
            self._kept(msg)

    def hello(self) -> dict:
        from .check import SUPPLY, has_supply
        r = self.run
        parts = []
        for p in r.board.get("parts", []):
            spec = r.models[p["name"]].spec
            parts.append({"name": p["name"], "model": p["model"], "bus": p.get("bus"),
                          "inputs": spec.get("inputs", {}), "values": r.models[p["name"]].current_inputs(),
                          "fidelity": spec.get("fidelity"), **({"motor": True} if "motor" in spec else {})})
        return {"t": "hello", "protocol": PROTOCOL, "engine": r.engine.name, "board": r.board.get("name"),
                "vdd": self.vdd, **({"supply": list(SUPPLY)} if has_supply(r.board) else {}),   # the volts that `supply` takes
                **({"usb": "plugged"} if r.board.get("uart") == "usb" and hasattr(r.engine, "usb") else {}),
                "platform": r.board.get("platform") or r.board.get("machine"), "slice_s": self.slice,
                "watch": r.watch, "parts": parts, "gpio_parts": [self._gpio_hello(g) for g in self.gpio.values()],
                **({"updates": True} if self.updates else {}), "services": sorted(r.services), "served": sorted(getattr(r, "served", {}) or {}),
                "served_on": {str(k): v for k, v in (getattr(r, "served", {}) or {}).items()},   # device -> host port
                **({"modbus_devices": sorted(r.services["modbus"].devices)} if "modbus" in r.services else {})}

    @staticmethod
    def _gpio_hello(g: dict) -> dict:
        from .gpioparts import TYPES, params
        where = f"{g['via']['part']}.{g['via']['pin']}" if g.get("via") else None
        return {"name": g["name"], "type": g["type"], "pin": g.get("pin") or where, **({"pins": g["pins"]} if g.get("pins") else {}),
                "dir": TYPES[g["type"]]["dir"],
                "input": TYPES[g["type"]].get("input"), "params": params(g)}

    def stop(self):
        self.stop_event.set()
        self.running.set()

    def pause(self):
        self.inputs.put(("pause",))

    def resume(self):
        self.inputs.put(("resume",))
        self.running.set()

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

    def probe(self, pin: str, on: bool = True):
        """Voltmeter on a pin (S3-09a): after every slice a `meter` message with what the pin read over it,
        sent when the reading changes; `on: false` takes the probe away."""
        self.inputs.put(("probe", str(pin), bool(on)))

    def capture(self, seconds: float, pins=None):
        """Logic analyzer: every edge of the watched pins (or `pins` of them) for the next `seconds` of
        virtual time, sent at once as a `capture` message; the slice stream still coalesces as usual."""
        seconds = float(seconds)
        if not CAPTURE_MIN_S <= seconds <= CAPTURE_MAX_S:
            raise ValueError(f"capture: {seconds} s, allowed {CAPTURE_MIN_S} to {CAPTURE_MAX_S} s")
        self.inputs.put(("capture", seconds, list(pins) if pins else None))

    # --- the session ---
    def one_slice(self):
        self._slice_t0 = self.run.vt
        self.run.advance(self.slice)
        self._changes()
        self._update_changes()
        self._battery_changes()
        self._memory_changes()
        self._coverage_changes()
        self._check_faults()

    def run_forever(self, max_s: float | None = None, record: bool = True):
        """Runs until stop() or max_s of virtual time; blocks. Errors end the session with an "end" message."""
        r = self.run
        self._rec = open(self.out / "session.jsonl", "w") if record else None
        wall = time.time()
        try:
            r.start()
            self._chip_motors = {n: m for n, m in r.models.items() if hasattr(m, "motor_state")}
            self._motors.update({n: m.motor for n, m in self._chip_motors.items()})
            self._update_setup()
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
                self.one_slice()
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
