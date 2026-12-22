# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Scenario runner: firmware + board + timeline of stimuli and expectations -> report.json.

Virtual time advances in small slices (QUANTUM) through the engine's monitor, so each expectation is
checked against what the firmware printed or put on the bus by a given virtual time. The device models
run in this process; a `set` step changes a model input between two slices.
"""
import json
import re
import socket
import threading
import time
from pathlib import Path


from . import __version__, model
from .check import FORMAT, check
from .bridge import ModelServer, SpiBusServer
from .services import GUEST_IP, GUEST_PORTS
from .services.http import HttpStub
from .services.ble import NUS_RX, BleController
from .services.gps import GpsReceiver
from .services.cellmodem import QuectelModem
from .services.modbus import ModbusBus
from .services.can import CanBus
from .services.espnow import EspNowService
from .services.mqtt import MqttBroker, topic_matches
from .services.udp import DhcpServer, DnsServer, SntpServer, UdpHandlers, UdpNet
from .engines import qemu, renode
from .engines.renode import EngineError

ENGINES = {"renode": (renode.Renode, renode.default_exe), "qemu": (qemu.Qemu, qemu.default_exe)}

QUANTUM = 0.1   # seconds of virtual time per monitor round trip


def seconds(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([\d.]+)\s*(ms|s)?\s*", str(v))
    if not m:
        raise ValueError(f"not a duration: {v!r}")
    return float(m.group(1)) / (1000.0 if m.group(2) == "ms" else 1.0)


class PinPart:
    """A single-wire sensor's stand-in for the bus servers: inputs go to the model and mark the frame stale."""
    def __init__(self, model):
        self.model, self.lock, self.dirty, self.trace = model, threading.Lock(), False, []   # no bus trace

    def set_input(self, name, value):
        with self.lock:
            self.model.set_input(name, value)
            self.dirty = True

    def close(self):
        pass


class ScenarioError(ValueError):
    def __init__(self, problems: list):
        super().__init__(f"{len(problems)} problem(s) in the scenario: " + "; ".join(problems))
        self.problems = problems


class Run:
    def __init__(self, scenario: Path, out: Path, exe: str | None = None):
        self.path = scenario.resolve()
        self.base = self.path.parent
        self.sc, self.board, problems = check(self.path)
        if problems:
            raise ScenarioError(problems)
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        kind = self.board.get("engine", "renode")
        if kind not in ENGINES:
            raise EngineError(f"unknown engine {kind!r}; known: {', '.join(ENGINES)}")
        self.engine_cls, find_exe = ENGINES[kind]
        if exe:
            self.exe = exe
        elif kind == "qemu" and self.board.get("machine") == "esp32c3":
            self.exe = qemu.riscv_exe()   # the RISC-V chips run on qemu-system-riscv32
        else:
            self.exe = find_exe()
        self.vt = 0.0
        # realtime: virtual time follows the wall clock, as in an interactive session (S3-01); the runner
        # waits after each slice; realtime_lag_max_s records how far the engine fell behind the wall clock.
        self.realtime, self.rt0, self.rt_lag = bool(self.board.get("realtime")), None, 0.0
        self.timeout = seconds(self.sc.get("timeout", "10s"))
        self.uart, self._uart_off = [], 0   # (virtual seconds, line)
        self.uart_path = out / "uart.log"
        self.parts, self.models, self.services, self.spi_buses = {}, {}, {}, {}
        self.pin_events, self.pin_level = [], {}   # (pin, level, at_s, previous level or None)
        steps = self.sc.get("steps", [])
        self.watch = list(dict.fromkeys(st["expect"][k]["name" if k == "pin" else "pin"] for st in steps
                                        for k in ("pin", "pwm", "ws2812") if k in st.get("expect", {})))
        self.dac_events = []   # (pin, mV, at_s) of the DAC outputs
        self.pwm_events = []   # (pin, duty %, Hz, at_s) with pwm_summary (QEMU LEDC)
        self.wired = [(p["name"], line, pin) for p in self.board.get("parts", [])
                      for line, pin in p.get("lines", {}).items()]   # model line -> board pin
        self.pin_parts = [(p["name"], p.get("pin") or p.get("pins")) for p in self.board.get("parts", []) if p["bus"] == "pin"]
        self.uses_pins = bool(self.pin_parts) or bool(self.watch) or any("drive" in st or "analog" in st or "dac" in st.get("expect", {}) for st in steps) or bool(self.wired)

    # --- hibernation (S3-02, Renode) ---
    def can_hibernate(self) -> bool:
        """Renode sessions: every bridge and service connects again after Load (I2C/SPI/GPIO parts, CAN, UART links)."""
        return hasattr(self.engine, "hibernate")

    def hibernate(self, path: Path):
        """The engine's state to `path` and its process ended; the models and services stay here."""
        self._read_uart()
        with open(self.uart_path, "rb") as f:   # a line the firmware had not finished goes on in the next file
            f.seek(self._uart_off)
            self._uart_carry = getattr(self, "_uart_carry", b"") + f.read()
        self.engine.hibernate(path)

    def wake(self, path: Path):
        self._wakes = getattr(self, "_wakes", 0) + 1
        self.uart_path, self._uart_off = self.out / f"uart.{self._wakes}.log", 0
        self.engine.wake(path, self.uart_path)

    # --- engine time and output ---
    def _read_uart(self):
        if not self.uart_path.exists():
            return
        with open(self.uart_path, "rb") as f:
            f.seek(self._uart_off)
            data = f.read()
        nl = data.rfind(b"\n")
        if nl < 0:
            return
        self._uart_off += nl + 1
        data, self._uart_carry = getattr(self, "_uart_carry", b"") + data, b""
        for line in data[: nl + 1].decode(errors="replace").splitlines():
            self.uart.append((round(self.vt, 3), line.rstrip("\r")))

    def advance(self, dt: float):
        if getattr(self, "cpu_setup", None) is None:   # engine CPU spent before the first slice: start-up
            from .engines.cpu import tree_cpu_s
            self.cpu_setup = tree_cpu_s(self.engine.proc.pid)
        while dt > 1e-9:
            d = min(QUANTUM, dt)
            self.engine.run_for(d)
            self.vt = self.engine.now   # the engine's own clock (QEMU stops a little after the slice)
            dt -= d
            if self.realtime:
                if self.rt0 is None:
                    self.rt0 = time.monotonic() - self.vt
                ahead = self.vt - (time.monotonic() - self.rt0)
                if ahead > 0:
                    time.sleep(ahead)
                else:
                    self.rt_lag = max(self.rt_lag, -ahead)
            self._read_uart()
            self._read_pins()
            self._drive_lines()
            if "gps" in self.services:
                self.services["gps"].tick(self.vt)
            if "modem" in self.services:
                self.services["modem"].tick(self.vt)

    def _arm(self, part, pin):
        with self.parts[part].lock:
            self.parts[part].dirty = False
            m = self.models[part]
            what = m.echo() if hasattr(m, "echo") else m.onewire() if hasattr(m, "onewire") else \
                m.hx711() if hasattr(m, "hx711") else m.frame()
        if hasattr(m, "hx711"):   # a clocked ADC: the firmware's PD_SCK edges shift DOUT (HX711)
            self.engine.arm_hx711(pin["sck"], pin["dout"], what)
        elif hasattr(m, "echo"):   # trigger pulse on one pin, echo pulse on another (HC-SR04)
            self.engine.arm_echo(pin["trig"], pin["echo"], what)
        elif hasattr(m, "onewire"):   # a 1-Wire device answering slots (DS18B20)
            self.engine.arm_onewire(pin, what)
        else:
            self.engine.arm_wave(pin, what)

    def _drive_lines(self):
        """Model lines (data ready, interrupt) reach the board's pins between slices. A line the firmware's
        read pulled low is driven low first, then time passes for the model (tick): a new sample raises it
        again, so the firmware sees a rising edge per sample."""
        for m in self.models.values():   # models that follow time (an RTC) read the clock here
            m.now = self.vt
        if hasattr(self.engine, "read_violations"):   # 1-Wire slots that were neither a 1 nor a 0
            for pin, at in self.engine.read_violations():
                for part, ppin in self.pin_parts:
                    if ppin == pin:
                        self.models[part].dropped = getattr(self.models[part], "dropped", 0) + 1
        if hasattr(self.engine, "read_waves"):   # a frame went out: the sensor measures for the next read
            for pin, at in self.engine.read_waves():
                for part, ppin in self.pin_parts:
                    if ppin == pin and hasattr(self.models[part], "frame_sent"):
                        with self.parts[part].lock:
                            self.models[part].frame_sent(at)
                            self.parts[part].dirty = True
        for part, pin in self.pin_parts:   # an input changed: the next frame carries the new value
            if self.parts[part].dirty:
                self._arm(part, pin)
        for tick in (False, True):
            for part, line, pin in self.wired:
                with self.parts[part].lock:
                    if tick:
                        self.models[part].tick()
                    changes = dict(self.models[part].line_changes())
                if line in changes:
                    self.engine.drive(pin, changes[line])

    def _read_pins(self):
        if not self.uses_pins:
            return
        for pin, level, t in self.engine.read_gpio():
            prev = self.pin_level.get(pin)
            self.pin_level[pin] = level
            self.pin_events.append((pin, level, round(t, 9), prev))   # ns: WS2812 bits are 0.3 / 0.9 us
        if hasattr(self.engine, "read_dac"):
            self.dac_events += [(p, mv, round(t, 9)) for p, mv, t in self.engine.read_dac()]
        if hasattr(self.engine, "read_pwm"):
            self.pwm_events += [(p, round(d, 2), round(hz, 2), round(t, 9)) for p, d, hz, t in self.engine.read_pwm()]

    # --- setup ---
    def start(self):
        clock = lambda: round(self.vt, 3)   # noqa: E731
        spi, muxed = {}, []
        for p in self.board.get("parts", []):
            m = model.load(p["model"])
            m.strict = not self.board.get("lenient", False)
            for k, v in (p.get("set") or {}).items():
                m.set_input(k, v)
            self.models[p["name"]] = m
            if p["bus"] == "pin":   # single-wire sensor: the engine plays its frame (arm_wave), no bus server
                self.parts[p["name"]] = PinPart(m)
            elif p["bus"].startswith(("spi", "lpspi")):   # one server per SPI bus, devices told apart by chip select
                spi.setdefault(p["bus"], []).append((p["name"], p["cs"], m))
                if p.get("dc"):   # data/command pin of a display controller: its level goes to the model
                    m.dc_pin = p["dc"]
            elif p.get("mux"):   # behind a TCA9548A: routed below, once every model is loaded
                muxed.append(p)
            else:
                self.parts[p["name"]] = ModelServer(m, p["address"], clock)
        if muxed:
            from .i2cmux import serve
            self.parts.update(serve(muxed, self.models, clock, ModelServer))
        for bus, devs in spi.items():
            self.spi_buses[bus] = srv = SpiBusServer(devs, clock)
            for part in srv.by_cs.values():
                self.parts[part.name] = part
        svc = self.sc.get("services", {})
        if "http" in svc:
            routes = [dict(r, file=str((self.base / r["file"]).resolve())) if "file" in r else r
                      for r in svc["http"].get("routes", [])]
            for r in routes:
                if "file" in r and not Path(r["file"]).is_file():
                    raise EngineError(f"services.http route {r['path']}: file {r['file']} not found (build it first)")
            self.services["http"] = HttpStub(routes, clock)
        if "mqtt" in svc:
            self.services["mqtt"] = MqttBroker(clock)
        if "ble" in svc:
            self.services["ble"] = BleController(clock)
        if "modbus" in svc:
            self.services["modbus"] = ModbusBus(clock, svc["modbus"])
        if "gps" in svc:
            self.services["gps"] = GpsReceiver(clock, svc["gps"])
        if "can" in svc:
            self.services["can"] = CanBus(clock, svc["can"])
        self.udp_net = None
        netparts = [m for m in self.models.values() if hasattr(m, "attach_network")]   # W5500: S2-08
        if "sntp" in svc or "dns" in svc or "espnow" in svc or netparts:   # UDP services (services/udp.py)
            # QEMU: frames through the runner; Ethernet parts (W5500) call the handlers directly
            qemu_nat = self.board.get("engine") == "qemu" and self.board.get("network") == "user"
            self.udp_net = UdpNet() if qemu_nat else UdpHandlers()
            if netparts:
                self.services["dhcp"] = DhcpServer(self.udp_net, clock)
            if "espnow" in svc:
                self.services["espnow"] = EspNowService(self.udp_net, clock, svc["espnow"].get("peers", []))
            if "sntp" in svc:
                self.services["sntp"] = SntpServer(self.udp_net, clock, svc["sntp"].get("time"))
            if "dns" in svc:
                self.services["dns"] = DnsServer(self.udp_net, clock, svc["dns"].get("names"))
        forwards = [(GUEST_PORTS[k], v.port) for k, v in self.services.items() if k in GUEST_PORTS]
        for m in netparts:
            m.attach_network({(GUEST_IP, g): ("127.0.0.1", h) for g, h in forwards}, self.udp_net.handlers, clock)
        if "modem" in svc:   # a cellular modem's sockets reach the same services (S3-11)
            self.services["modem"] = QuectelModem(clock, svc["modem"], {(GUEST_IP, g): ("127.0.0.1", h) for g, h in forwards},
                                                  (svc.get("dns") or {}).get("names"))
        self.served = {}    # device port -> free host port that QEMU forwards to it
        for port in self.board.get("serve", []):
            with socket.socket() as t:
                t.bind(("127.0.0.1", 0))
                self.served[port] = t.getsockname()[1]
        for m in netparts:   # an Ethernet part takes the requests to the device itself (no QEMU hostfwd)
            if hasattr(m, "attach_serve"):
                m.attach_serve(self.served)
        firmware = (self.base / self.sc["firmware"]).resolve()
        if not firmware.exists():
            raise EngineError(f"firmware not found: {firmware} (build it first)")
        if self.uart_path.exists():
            self.uart_path.unlink()
        extra = {"watch": self.watch, "spi": self.spi_buses}
        serials = {}   # device UART number -> a link with .port (QEMU connects) / .connect (Renode serves)
        if "modbus" in self.services:
            serials[self.services["modbus"].uart] = self.services["modbus"]
        if "gps" in self.services:
            serials[self.services["gps"].uart] = self.services["gps"]
        if "modem" in self.services:
            serials[self.services["modem"].uart] = self.services["modem"]
        if serials:
            extra["serials"] = serials
        if "can" in self.services:
            extra["can"] = self.services["can"]
        if self.board.get("engine") == "qemu":
            extra["gpio"] = self.uses_pins
            if isinstance(self.udp_net, UdpNet):   # frames through QEMU's NAT; an Ethernet part has its own path
                extra["udp"] = self.udp_net
            if "ble" in self.services:            # UART1 to the BLE controller model
                extra["ble"] = self.services["ble"]
        self.engine = self.engine_cls(self.exe, self.board, firmware, self.parts, self.uart_path, self.out,
                                      forwards=forwards,
                                      hostfwd=[(h, g) for g, h in self.served.items()], **extra)
        self.engine_version = self.engine.version
        for part, pin in self.pin_parts:   # idle level, then what the sensor answers the firmware's start with
            if not hasattr(self.engine, "arm_wave"):
                raise EngineError(f"{part}: pin sensors need the QEMU or Renode engine")
            if isinstance(pin, str):
                self.engine.drive(pin, 1)        # single wire: the pull-up holds it high
            elif "echo" in pin:
                self.engine.drive(pin["echo"], 0)   # echo output idles low
            self._arm(part, pin)                    # (an HX711 puts DOUT high itself when armed)
        for g in self.board.get("gpio_parts", []):   # a TM1637 module: pull-ups on both lines, the chip's ACK
            if g.get("type") == "tm1637":            # armed before the firmware's first frame (simora/tm1637.py)
                for role in ("clk", "dio"):
                    self.engine.drive(g["pins"][role], 1)
                if hasattr(self.engine, "arm_tm1637"):
                    self.engine.arm_tm1637(g["pins"]["clk"], g["pins"]["dio"])
            if g.get("type") == "keypad":            # a key matrix: no key held
                if not hasattr(self.engine, "arm_keypad"):
                    raise EngineError(f"{g['name']}: the keypad needs the QEMU or Renode engine")
                self._kp_slot = getattr(self, "_kp_slot", {})
                if len(self._kp_slot) >= 2:
                    raise EngineError(f"{g['name']}: at most two keypads")
                self._kp_slot[g["name"]] = len(self._kp_slot)
                rows = [g["pins"][r] for r in sorted(g["pins"]) if r.startswith("r")]
                cols = [g["pins"][c] for c in sorted(g["pins"]) if c.startswith("c")]
                self.engine.arm_keypad(self._kp_slot[g["name"]], rows, cols, 0)
            if g.get("type") in ("amux16", "amux8"):  # an analog multiplexer: every channel at 0 V
                if not hasattr(self.engine, "arm_amux"):
                    raise EngineError(f"{g['name']}: the analog multiplexer needs the QEMU or Renode engine")
                self._am_slot = getattr(self, "_am_slot", {})
                if len(self._am_slot) >= 2:
                    raise EngineError(f"{g['name']}: at most two analog multiplexers")
                self._am_slot[g["name"]] = len(self._am_slot)
                sel = [g["pins"][f"s{i}"] for i in range(4 if g["type"] == "amux16" else 3)]
                self.engine.arm_amux(self._am_slot[g["name"]], sel, g["pins"]["sig"], [0.0] * (2 ** len(sel)))
            if g.get("type") == "shift165":          # a 74HC165: every switch open (the inputs' pull-ups high)
                if not hasattr(self.engine, "arm_shift165"):
                    raise EngineError(f"{g['name']}: the 74HC165 needs the QEMU or Renode engine")
                self.engine.arm_shift165(g["pins"]["sh_ld"], g["pins"]["clk"], g["pins"]["qh"], 0xFF)
        for part, line, pin in self.wired:   # the level the model holds at power-up
            self.models[part].line_changes()
            self.engine.drive(pin, self.models[part].lines.get(line, 0))
        if hasattr(self.engine, "line_id"):   # from now a line that changes during a bus transfer rides on the
            for part, line, pin in self.wired:   # bridge's answer and reaches the pin on the same bus cycle
                srv = self.parts.get(part)
                if hasattr(srv, "line_pins"):
                    srv.line_pins[line] = self.engine.line_id(pin)

    def save_displays(self) -> dict:
        out = {}
        for name, m in self.models.items():
            if hasattr(m, "png"):
                m.png(self.out / f"{name}.png")
                out[name] = {"png": f"{name}.png", "width": m.w, "height": m.mux, "on": m.on,
                             "lit": m.lit(), "sha256": m.bitmap_sha256()}
        return out

    # --- steps ---
    def _dac(self, name: str):
        """(last, min, max) mV of a DAC pin over the step window (the value held when it began counts), or None."""
        ev = [(mv, at) for p, mv, at in self.dac_events if p == name]
        before = [mv for mv, at in ev if at < self._pin_since - 1e-9]
        vals = before[-1:] + [mv for mv, at in ev if at >= self._pin_since - 1e-9]
        return (vals[-1], min(vals), max(vals)) if vals else None

    def _pwm(self, name: str):
        """(duty %, Hz) of the last full period of a pin since the step began, or None."""
        ev = [(lv, at) for pin, lv, at, prev in self.pin_events
              if pin == name and at >= self._pin_since - 1e-9 and prev is not None and prev != lv]
        rises = [i for i, (lv, _) in enumerate(ev) if lv == 1]
        for a, b in zip(reversed(rises[:-1]), reversed(rises[1:])):
            falls = [at for lv, at in ev[a + 1:b] if lv == 0]
            if falls:
                period = ev[b][1] - ev[a][1]
                if period > 0:
                    return 100.0 * (falls[0] - ev[a][1]) / period, 1.0 / period
            break
        return None

    def _ws2812(self, name: str):
        """The last complete WS2812 frame on a pin since the step began: bytes as sent (GRB per LED), or None.
        A bit is a high pulse (1: longer than 0.55 us); a frame ends with the line low for 50 us or more."""
        ev = [(lv, at) for pin, lv, at, prev in self.pin_events
              if pin == name and at >= self._pin_since - 1e-9 and prev is not None and prev != lv]
        frames, bits, rise, last = [], [], None, None
        for lv, at in ev:
            if lv == 1:
                if last is not None and at - last >= 50e-6 and bits:
                    frames.append(bits)
                    bits = []
                rise = at
            elif rise is not None:
                bits.append(1 if at - rise > 0.55e-6 else 0)
                last, rise = at, None
        if bits and last is not None and self.vt - last >= 50e-6 and rise is None:
            frames.append(bits)
        for f in reversed(frames):
            if len(f) % 8 == 0:
                return bytes(int("".join(map(str, f[i:i + 8])), 2) for i in range(0, len(f), 8))
        return None

    @staticmethod
    def _ws2812_leds(frame: bytes) -> list:
        return [f"#{frame[i + 1]:02x}{frame[i]:02x}{frame[i + 2]:02x}" for i in range(0, len(frame) - 2, 3)]

    def _expect(self, e: dict, mark: int, tmark: int):
        """Returns (found, detail) for an expectation over output since the step started."""
        if "uart" in e:
            rx = re.compile(e["uart"])
            for at, line in self.uart[mark:]:
                if rx.search(line):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "i2c" in e:
            spec = e["i2c"]
            srv = self.parts[spec["device"]]
            want = "W %02X " % srv.address + " ".join(f"{b:02X}" for b in spec["write"])
            for at, line in srv.trace if spec.get("any_time", True) else srv.trace[tmark:]:
                if line == want or line.startswith(want + " "):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "display" in e:
            want = e["display"]
            m = self.models[want["device"]]
            lit = m.lit(want.get("region"))
            lo, hi = want.get("lit", {}).get("min", 0), want.get("lit", {}).get("max", float("inf"))
            ok = (("powered" not in want or m.on == want["powered"]) and lo <= lit <= hi
                  and ("sha256" not in want or m.bitmap_sha256() == want["sha256"])
                  and ("text" not in want or (hasattr(m, "text") and re.search(want["text"], m.text()) is not None))
                  and ("backlight" not in want or getattr(m, "backlight", None) == want["backlight"]))
            if ok and ("text" in want or "backlight" in want):
                return True, {"at_s": round(self.vt, 3), "line": f"{want['device']}: {m.text()!r}"}
            return (True, {"at_s": round(self.vt, 3), "line": f"{want['device']}: {lit} lit pixels"}) if ok else (False, None)
        if "spi" in e:
            spec = e["spi"]
            want = "T " + " ".join(f"{b:02X}" for b in spec["write"])
            part = self.parts[spec["device"]]
            for at, line in part.trace if spec.get("any_time", True) else part.trace[tmark:]:
                if line == want or line.startswith(want + " "):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "pwm" in e:
            m = self._pwm(e["pwm"]["pin"])
            if m:
                duty, hz = m
                lo, hi = e["pwm"].get("duty", [0, 100])
                flo, fhi = e["pwm"].get("hz", [0, float("inf")])
                if lo - 1e-9 <= duty <= hi + 1e-9 and flo <= hz <= fhi:
                    return True, {"at_s": round(self.vt, 3), "line": f"{e['pwm']['pin']} {duty:.1f} % {hz:.1f} Hz"}
            return False, None
        if "dac" in e:
            d = e["dac"]
            m = self._dac(d["pin"])
            if m:
                ok = all(d[key][0] - 1e-9 <= v <= d[key][1] + 1e-9
                         for key, v in zip(("mv", "min", "max"), m) if key in d)
                if ok:
                    return True, {"at_s": round(self.vt, 3), "line": f"{d['pin']} {m[0]} mV (min {m[1]}, max {m[2]})"}
            return False, None
        if "ws2812" in e:
            w = e["ws2812"]
            f = self._ws2812(w["pin"])
            if f is not None:
                leds = self._ws2812_leds(f)
                if leds == [c.lower() for c in w["leds"]]:
                    return True, {"at_s": round(self.vt, 3), "line": f"{w['pin']} " + " ".join(leds)}
            return False, None
        if "pin" in e:
            want = e["pin"]
            name = want["name"]
            if "level" in want and self.pin_level.get(name) == want["level"] and not e.get("new", False):
                return True, {"at_s": round(self.vt, 3), "line": f"{name} = {want['level']}"}
            since = self._pin_since   # by time, not by list position: QEMU may stop a few ms after a
            for pin, level, at, prev in self.pin_events:   # slice end, and outputs from then belong later
                if pin != name or at < since - 1e-9:
                    continue
                if "level" in want and level == want["level"]:
                    return True, {"at_s": round(at, 3), "line": f"{name} = {level}"}
                edge = want.get("edge")
                if edge and prev is not None and prev != level and (
                        edge == "any" or (edge == "rising") == (level == 1)):
                    return True, {"at_s": round(at, 3), "line": f"{name} {'rising' if level else 'falling'}"}
            return False, None
        if "http" in e:
            want = e["http"]
            for q in self.services["http"].requests[mark:]:
                if ((not want.get("method") or q["method"] == want["method"])
                        and re.search(want.get("path", ""), q["path"]) and re.search(want.get("body", ""), q["body"])):
                    return True, {"at_s": q["at_s"], "line": f"{q['method']} {q['path']} -> {q['status']}"}
            return False, None
        if "mqtt" in e:
            want = e["mqtt"]
            for m in self.services["mqtt"].messages[mark:]:
                if topic_matches(want["topic"], m["topic"]) and re.search(want.get("payload", ""), m["payload"]):
                    return True, {"at_s": m["at_s"], "line": f"{m['topic']} {m['payload']}"}
            return False, None
        if "can" in e:
            want = e["can"]
            for f in self.services["can"].frames[mark:]:
                if f["dir"] == "rx" and f["id"] == want["id"] and f["ext"] == want.get("ext", f["ext"]) \
                        and f["data"][:len(want.get("data", []))] == want.get("data", []):
                    return True, {"at_s": f["at_s"], "line": f"{f['id']:x} " + " ".join(f"{b:02x}" for b in f["data"])}
            return False, None
        if "file" in e:
            want = e["file"]
            with self.parts[want["device"]].lock:
                data = self.models[want["device"]].read_file(want["path"])
            if want.get("missing"):
                ok = data is None
            else:
                ok = data is not None and re.search(want.get("contains", ""), data.decode(errors="replace")) is not None
            return (True, {"at_s": round(self.vt, 3), "line": f"{want['path']}: " + ("missing" if data is None
                    else f"{len(data)} bytes")}) if ok else (False, None)
        if "gps" in e:
            for ev in self.services["gps"].events[mark:]:
                if ev["kind"] == "rx" and re.search(e["gps"]["received"], ev["text"]):
                    return True, {"at_s": ev["at_s"], "line": ev["text"]}
            return False, None
        if "modem" in e:   # sent: a command line from the firmware; urc / net: what the modem reported or did
            want = e["modem"]
            for ev in self.services["modem"].events[mark:]:
                for key, kind in (("sent", "cmd"), ("urc", "urc"), ("net", "net")):
                    if key in want and ev["kind"] == kind and re.search(want[key], ev["text"]):
                        return True, {"at_s": ev["at_s"], "line": ev["text"]}
            return False, None
        if "modbus" in e:
            want = e["modbus"]
            for ev in self.services["modbus"].events[mark:]:
                if ev.get("device") != want["device"]:
                    continue
                if (("read" in want and ev["kind"] == "read" and ev["table"] == want["read"])
                        or ("write" in want and ev["kind"] == "write" and ev["table"] == want["write"])
                        or ("exception" in want and ev["kind"] == "exception" and ev["code"] == want["exception"])) \
                        and want.get("addr", ev.get("addr")) == ev.get("addr") \
                        and ("value" not in want or (ev.get("values") or [None])[0] == want["value"]):
                    return True, {"at_s": ev["at_s"], "line": " ".join(f"{k}={v}" for k, v in ev.items() if k != "at_s")}
            return False, None
        if "ble" in e:
            want = e["ble"]
            for ev in self.services["ble"].events[mark:]:
                k = ev["kind"]
                if ("advertising" in want and k == "advertising" and re.search(want["advertising"], ev["name"])) \
                        or ("ready" in want and k == "ready") or ("disconnected" in want and k == "disconnected") \
                        or ("refused" in want and k == "refused") \
                        or ("notify" in want and k == "notify" and re.search(want["notify"], ev["data"])
                            and want.get("char", ev["char"]) == ev["char"]):
                    return True, {"at_s": ev["at_s"], "line": f"{k} " + str({x: y for x, y in ev.items() if x not in ("at_s", "kind")})}
            return False, None
        if "espnow" in e:
            want = e["espnow"]
            for p in self.services["espnow"].packets[mark:]:
                if (not want.get("to") or p["to"] == want["to"].lower()) and re.search(want.get("data", ""), p["data"]):
                    return True, {"at_s": p["at_s"], "line": f"{p['to']} {p['data']}" + (" (acked)" if p["acked"] else "")}
            return False, None
        raise ValueError(f"unknown expectation: {e}")

    def _hint(self, e: dict) -> str:
        fatal = [l for _, l in self.uart if l.startswith("[F]")]
        if fatal:
            return f"the firmware stopped with a fatal error: {fatal[-1]}"
        if "uart" in e:
            if not self.uart:
                return f"no output on {self.board['uart']}: the firmware did not start, or it logs on another UART"
            return f"pattern {e['uart']!r} not seen; last line: {self.uart[-1][1]!r}"
        if "pwm" in e:
            m = self._pwm(e["pwm"]["pin"])
            if not m:
                return (f"no full PWM period on {e['pwm']['pin']} since the step began (no output, a constant level, or no "
                        "timer output on this pin; Renode before 1.17 does not route STM32F4 timer channels to pins)")
            return f"measured {m[0]:.1f} % at {m[1]:.1f} Hz on {e['pwm']['pin']}"
        if "dac" in e:
            m = self._dac(e["dac"]["pin"])
            if not m:
                return f"no DAC output on {e['dac']['pin']} (GPIO25 / GPIO26 of a qemu esp32 board, written by the firmware)"
            return f"{e['dac']['pin']}: last {m[0]} mV, min {m[1]}, max {m[2]} since the step began"
        if "ws2812" in e:
            w = e["ws2812"]
            f = self._ws2812(w["pin"])
            if f is None:
                return (f"no complete WS2812 frame on {w['pin']} since the step began (no RMT output on this pin, or "
                        "the line did not stay low 50 us after the last bit)")
            return f"last frame on {w['pin']}: " + " ".join(self._ws2812_leds(f))
        if "pin" in e:
            name = e["pin"]["name"]
            seen = [(lv, at) for pin, lv, at, _ in self.pin_events if pin == name]
            if not seen:
                return f"the firmware never drove {name} (not an output, or another pin in the firmware)"
            return f"{name} changes: " + ", ".join(f"{lv} at {at:g} s" for lv, at in seen[-6:])
        if "http" in e:
            reqs = self.services["http"].requests
            if not reqs:
                return "no request reached the HTTP stub (the device must use 10.0.2.100:80; is the network up?)"
            return "requests seen: " + "; ".join(f"{q['method']} {q['path']} -> {q['status']}" for q in reqs[-5:])
        if "mqtt" in e:
            b = self.services["mqtt"]
            if not b.messages:
                return f"no client published (clients connected: {len(b.clients)}; broker at 10.0.2.100:1883)"
            return "messages seen: " + "; ".join(f"{m['topic']}={m['payload']}" for m in b.messages[-5:])
        if "ble" in e:
            evs = self.services["ble"].events
            if not evs:
                return ("the BLE controller saw no advertising (did the firmware start NimBLE over UART1? sdkconfig: "
                        "CONFIG_BT_CONTROLLER_DISABLED, CONFIG_BT_NIMBLE_TRANSPORT_UART, port 1)")
            return "BLE events: " + "; ".join(f"{v['kind']} {v.get('name', v.get('data', ''))}".strip() for v in evs[-6:])
        if "can" in e:
            fr = [f for f in self.services["can"].frames if f["dir"] == "rx"]
            if not fr:
                return ("no CAN frame from the device (" + ("bridge connected" if self.services["can"].sock else
                        "the CAN bridge never connected") + ")")
            return "frames from the device: " + "; ".join(f"{f['id']:x} " + " ".join(f"{b:02x}" for b in f["data"])
                                                          for f in fr[-6:])
        if "file" in e:
            want = e["file"]
            with self.parts[want["device"]].lock:
                data = self.models[want["device"]].read_file(want["path"])
            if data is None:
                return f"{want['path']} is not on {want['device']} (8.3 names; did the firmware close or sync it?)"
            text = data.decode(errors="replace")
            return f"{want['path']}: {len(data)} bytes, ends {text[-80:]!r}"
        if "modem" in e:
            evs = self.services["modem"].events
            cmds = [ev["text"] for ev in evs if ev["kind"] == "cmd"]
            notes = [ev["text"] for ev in evs if ev["kind"] == "note"]
            return ((f"no AT command reached the modem on UART{self.services['modem'].uart}" if not cmds
                     else "last commands: " + "; ".join(cmds[-6:])) + ("; " + "; ".join(notes[-3:]) if notes else ""))
        if "gps" in e:
            rx = [ev["text"] for ev in self.services["gps"].events if ev["kind"] == "rx"]
            return ("nothing from the firmware reached the GPS on UART" + str(self.services["gps"].uart)
                    if not rx else "lines from the firmware: " + "; ".join(rx[-5:]))
        if "modbus" in e:
            evs = self.services["modbus"].events
            if not evs:
                return (f"no Modbus request reached the devices on UART{self.services['modbus'].uart} (right UART "
                        "and baud? frames with a bad CRC are listed as kind=crc)")
            return "Modbus: " + "; ".join(" ".join(f"{k}={v}" for k, v in ev.items() if k != "at_s") for ev in evs[-5:])
        if "espnow" in e:
            n = self.services["espnow"]
            if not n.packets:
                return ("no ESP-NOW packet from the device" + ("" if n.device else
                        " (it never started ESP-NOW: no hello on 10.0.2.100:7700)"))
            return "packets seen: " + "; ".join(f"{p['to']}={p['data']}" for p in n.packets[-5:])
        if "display" in e:
            want, m = e["display"], self.models[e["display"]["device"]]
            shown = f"{'on' if m.on else 'off'}, {m.lit(want.get('region'))} lit pixels"
            if hasattr(m, "text"):
                shown = f"{'on' if m.on else 'off'}, backlight {'on' if m.backlight else 'off'}, text {m.text()!r}"
            if "sha256" in want and m.bitmap_sha256() != want["sha256"]:
                shown += f", picture sha256 {m.bitmap_sha256()[:16]}... (wanted {want['sha256'][:16]}...)"
            return f"{want['device']} shows: {shown}; the firmware may not have written it yet, or wrote another picture"
        if "spi" in e:
            part = self.parts[e["spi"]["device"]]
            cycles = [l.split(" > ")[0][2:] for _, l in part.trace]
            if not cycles:
                return (f"no chip-select cycle on {part.cs} reached {part.name} (the firmware never pulled "
                        f"{part.cs} low, or it drives another pin)")
            return "cycles seen (MOSI): " + "; ".join(sorted(set(cycles))[:8])
        if "i2c" in e:
            srv = self.parts[e["i2c"]["device"]]
            writes = sorted({l for _, l in srv.trace if l.startswith("W ")})
            return "writes seen: " + ("; ".join(writes) if writes else "none (the firmware never wrote to this device)")
        return ""

    def _request(self, q: dict, st: dict) -> dict:
        """HTTP request from the host to a server on the device. The call runs in a thread so virtual time keeps
        advancing while the guest answers; connection errors are retried (the server may not listen yet)."""
        host_port = self.served[q["port"]]
        box = {}
        stop = threading.Event()
        method, path, body = q.get("method", "GET"), q["path"], q.get("body", "")
        accept = "Accept-Encoding: gzip\r\n" if q.get("gzip", True) else ""   # as a browser asks

        def go():
            while not stop.is_set():
                try:
                    with socket.create_connection(("127.0.0.1", host_port), timeout=3) as c:
                        c.sendall((f"{method} {path} HTTP/1.0\r\nHost: device\r\n{accept}Content-Length: {len(body)}\r\n\r\n"
                                   + body).encode())
                        data = b""
                        while not _http_complete(data) and (chunk := c.recv(4096)):
                            data += chunk   # a server that keeps the connection open (esp_http_server) ends at
                                            # Content-Length, one that closes it at the close
                    if data:
                        box["raw"] = data
                        return
                except OSError:
                    pass
                stop.wait(0.2)

        start, within = self.vt, seconds(q.get("within", "5s"))
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive() and self.vt - start < within - 1e-9 and self.vt < self.timeout - 1e-9:
            self.advance(QUANTUM)
        stop.set()
        th.join(1)
        out = {"step": _describe(st), "at_s": round(self.vt, 3)}
        raw = box.get("raw")
        if raw is None:
            return {**out, "result": "fail", "hint": f"no answer from the device on port {q['port']} within "
                    f"{within:g} s (is the server listening, and the port in board.serve?)"}
        head, text, encoding = _http_parts(raw)
        status = int(head.split(" ", 2)[1]) if head.startswith("HTTP/") else 0
        self.replies = getattr(self, "replies", []) + [{"port": q["port"], "path": path, "status": status, "body": text[:200],
                                                         **({"encoding": encoding} if encoding else {})}]
        want = q.get("status")
        if (status != want) if want else not 200 <= status < 300:
            return {**out, "result": "fail", "hint": f"status {status}, expected {want or '2xx'}; body: {text[:80]!r}"}
        if "reply" in q and not re.search(q["reply"], text):
            return {**out, "result": "fail", "hint": f"reply /{q['reply']}/ not in the body: {text[:120]!r}"}
        return {**out, "result": "pass"}

    def _ws_request(self, q: dict, st: dict) -> dict:
        """A WebSocket from the host to the device: the upgrade (its accept key checked), the `send` messages
        as masked text frames, then messages read until one matches `reply`; closed with a close frame. Runs in
        a thread like _request, so virtual time keeps advancing while the device answers."""
        host_port = self.served[q["port"]]
        sends = q.get("send", [])
        sends = [sends] if isinstance(sends, str) else list(sends)
        want = re.compile(q["reply"]) if "reply" in q else None
        box = {"messages": []}
        stop = threading.Event()

        def go():
            while not stop.is_set():
                try:
                    with socket.create_connection(("127.0.0.1", host_port), timeout=3) as c:
                        box.update(_ws_session(c, q["path"], sends, want, box["messages"], stop))
                    return
                except OSError as e:
                    box["error"] = str(e)
                stop.wait(0.2)

        start, within = self.vt, seconds(q.get("within", "5s"))
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive() and self.vt - start < within - 1e-9 and self.vt < self.timeout - 1e-9:
            self.advance(QUANTUM)
        stop.set()
        th.join(1)
        out = {"step": _describe(st), "at_s": round(self.vt, 3)}
        status, got = box.get("status"), box["messages"]
        self.replies = getattr(self, "replies", []) + [{"port": q["port"], "path": q["path"], "status": status,
                                                         "ws": got[-5:]}]
        if status is None:
            return {**out, "result": "fail", "hint": f"no WebSocket answer on port {q['port']} within {within:g} s"
                    + (f" ({box['error']})" if box.get("error") else "")}
        if "status" in q:
            return {**out, "result": "pass" if status == q["status"] else "fail",
                    **({} if status == q["status"] else {"hint": f"upgrade status {status}, expected {q['status']}"})}
        if status != 101:
            return {**out, "result": "fail", "hint": f"upgrade status {status}, expected 101: {box.get('head', '')[:80]!r}"}
        if not box.get("accept_ok"):
            return {**out, "result": "fail", "hint": "Sec-WebSocket-Accept does not match the key (RFC 6455 4.2.2)"}
        if want and not box.get("matched"):
            return {**out, "result": "fail", "hint": f"no message matched /{q['reply']}/; last: {got[-3:]!r}"}
        return {**out, "result": "pass", "line": box.get("matched", "")}

    def steps(self) -> list:
        results, failed = [], False
        # Timed inputs go to an engine that can schedule them before anything runs: they then land at
        # exactly their time, however late the engine stops after a slice (QEMU: up to ~95 ms when idle).
        pre = set()
        if getattr(self.engine, "schedules_inputs", False):
            for n, st in enumerate(self.sc.get("steps", []), 1):
                if "drive" in st and "at" in st:
                    for pin, level in st["drive"].items():
                        self.engine.drive(pin, level, at=seconds(st["at"]))
                    pre.add(n)
        for n, st in enumerate(self.sc.get("steps", []), 1):
            r = {"n": n}
            if failed:
                r.update(step=_describe(st), result="skipped")
                results.append(r)
                continue
            scheduled = n in pre
            if "at" in st:
                target = seconds(st["at"])
                if target > self.vt + 1e-6:
                    self.advance(target - self.vt)
            if "analog" in st:
                for pin, volts in st["analog"].items():
                    self.engine.analog(pin, volts)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "drive" in st:
                for pin, level in ({} if scheduled else st["drive"]).items():
                    self.engine.drive(pin, level)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "link" in st:
                eth = [n for n, m in self.models.items() if hasattr(m, "attach_network")]
                if eth:          # an Ethernet part (W5500): its cable
                    for n in eth:
                        self.parts[n].set_input("link", 1.0 if st["link"] == "up" else 0.0)
                elif not hasattr(self.engine, "set_link"):
                    raise EngineError(f"engine {self.engine.name} cannot change the network link")
                else:
                    self.engine.set_link(st["link"] == "up")
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if st.get("hibernate"):
                if not self.can_hibernate():
                    raise EngineError(f"engine {self.engine.name} cannot hibernate a session")
                t0 = time.time()
                self.hibernate(self.out / "hibernate.save")
                self.wake(self.out / "hibernate.save")
                (self.out / "hibernate.save").unlink(missing_ok=True)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3), wall_s=round(time.time() - t0, 2))
            if "request" in st:
                q = st["request"]
                r.update(self._request(q["http"], st) if "http" in q else self._ws_request(q["ws"], st))
                failed = r["result"] == "fail"
            if "ble" in st and not isinstance(st.get("ble"), dict):
                b = self.services["ble"]
                if st["ble"] == "connect" and not b.connect():
                    raise EngineError("ble connect: the device is not advertising (or a phone is connected already)")
                if st["ble"] == "try_connect":
                    b.connect()   # refused or connected: the ble events say which
                if st["ble"] == "disconnect":
                    b.disconnect()
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "file" in st:
                f = st["file"]
                with self.parts[f["device"]].lock:
                    self.models[f["device"]].write_file(f["path"], f["data"].encode())
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "gps" in st:
                self.services["gps"].set(**st["gps"])
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "modem" in st:
                self.services["modem"].set(**st["modem"])
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "modbus" in st:
                m = dict(st["modbus"])
                self.services["modbus"].set(m.pop("device"), m)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "send" in st and "can" in st["send"]:
                if not self.services["can"].send(st["send"]["can"]):
                    raise EngineError("send can: the device's CAN controller is not on the bus (no bridge connection)")
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "send" in st and "ble" in st["send"]:
                m = st["send"]["ble"]
                if not self.services["ble"].write(m["data"].encode(), m.get("char", NUS_RX), m.get("response", True)):
                    raise EngineError("send ble: no phone connected and ready, or no such characteristic")
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            elif "send" in st and "can" not in st["send"]:
                if "mqtt" in st["send"]:
                    m = st["send"]["mqtt"]
                    self.services["mqtt"].publish(m["topic"], m["payload"], m.get("retain", False))
                else:
                    m = st["send"]["espnow"]
                    if not self.services["espnow"].send(m["from"], m["data"]):
                        raise EngineError("send espnow: the device has not started ESP-NOW (no hello on 10.0.2.100:7700)")
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "set" in st:
                for part, inputs in st["set"].items():
                    for k, v in inputs.items():
                        self.parts[part].set_input(k, v)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "expect" in st:
                e = st["expect"]
                start = self.vt
                within = seconds(e.get("within", self.timeout - self.vt))
                pool = {"uart": self.uart, "http": getattr(self.services.get("http"), "requests", []),
                        "mqtt": getattr(self.services.get("mqtt"), "messages", []), "pin": self.pin_events,
                        "espnow": getattr(self.services.get("espnow"), "packets", []),
                        "ble": getattr(self.services.get("ble"), "events", []),
                        "modbus": getattr(self.services.get("modbus"), "events", []),
                        "gps": getattr(self.services.get("gps"), "events", []),
                        "modem": getattr(self.services.get("modem"), "events", []),
                        "can": getattr(self.services.get("can"), "frames", [])}
                kind = next((k for k in pool if k in e), "pin" if "pwm" in e or "ws2812" in e or "dac" in e else "uart")
                mark = len(pool[kind]) if e.get("new", True) else 0
                self._pin_since = start if e.get("new", True) else 0.0
                tmark = {k: len(s.trace) for k, s in self.parts.items()}
                tm = tmark.get((e.get("i2c") or e.get("spi") or {}).get("device"), 0)
                absent = e.get("absent", False)   # uart only (schema): no such line for the whole 'within'
                while True:
                    ok, detail = self._expect(e, mark, tm)
                    if absent and ok:
                        r.update(step=_describe(st), result="fail", at_s=detail["at_s"], seen=[detail["line"]],
                                 hint="the line came although the step expects it not to")
                        failed = True
                        break
                    if absent and (self.vt - start >= within - 1e-9 or self.vt >= self.timeout - 1e-9):
                        r.update(step=_describe(st), result="pass" if self.vt - start >= within - 1e-9 else "fail",
                                 at_s=round(self.vt, 3))
                        failed = failed or r["result"] == "fail"
                        break
                    if ok:
                        r.update(step=_describe(st), result="pass", **detail)
                        break
                    if self.vt - start >= within - 1e-9 or self.vt >= self.timeout - 1e-9:
                        seen = ([l for _, l in self.uart[mark:]][-5:] if kind == "uart" else [])
                        r.update(step=_describe(st), result="fail", at_s=round(self.vt, 3),
                                 seen=seen, hint=self._hint(e))
                        failed = True
                        break
                    self.advance(QUANTUM)
            results.append(r)
        return results


WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _ws_frame(opcode: int, payload: bytes) -> bytes:
    """A client frame (FIN, masked, RFC 6455 5.2)."""
    import os
    import struct
    key = os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n))
    return head + key + bytes(b ^ key[i & 3] for i, b in enumerate(payload))


def _ws_read(c, stop) -> tuple[int, bytes] | None:
    """One server frame (opcode, payload), None when the connection closed or stop was set."""
    import struct

    def take(n):
        buf = b""
        while len(buf) < n:
            if stop.is_set():
                return None
            try:
                chunk = c.recv(n - len(buf))
            except socket.timeout:
                continue
            if not chunk:
                return None
            buf += chunk
        return buf
    h = take(2)
    if h is None:
        return None
    n = h[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", take(2) or b"\0\0")[0]
    elif n == 127:
        n = struct.unpack(">Q", take(8) or b"\0" * 8)[0]
    mask = take(4) if h[1] & 0x80 else None
    data = take(n) if n else b""
    if data is None:
        return None
    if mask:
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
    return h[0] & 0x0F, data


def _ws_session(c, path: str, sends: list, want, messages: list, stop) -> dict:
    """The handshake, the sends, the reads: what the step needs to judge."""
    import base64
    import hashlib
    import os
    key = base64.b64encode(os.urandom(16)).decode()
    c.sendall((f"GET {path} HTTP/1.1\r\nHost: device\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    c.settimeout(0.2)
    head = b""
    while b"\r\n\r\n" not in head and not stop.is_set():
        try:
            chunk = c.recv(1)
        except socket.timeout:
            continue
        if not chunk:
            break
        head += chunk
    text = head.decode("latin-1")
    status = int(text.split(" ", 2)[1]) if text.startswith("HTTP/") else None
    out = {"status": status, "head": text}
    if status != 101:
        return out
    m = re.search(r"(?im)^sec-websocket-accept:\s*(\S+)", text)
    expect = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    out["accept_ok"] = bool(m) and m.group(1) == expect
    for s in sends:
        c.sendall(_ws_frame(0x1, s.encode()))
    while want and not stop.is_set():
        f = _ws_read(c, stop)
        if f is None:
            break
        op, data = f
        if op == 0x8:
            break
        if op == 0x1:
            msg = data.decode("utf-8", "replace")
            messages.append(msg)
            if want.search(msg):
                out["matched"] = msg
                break
    try:
        c.sendall(_ws_frame(0x8, b"\x03\xe8"))   # 1000, normal closure
    except OSError:
        pass
    return out


def _http_parts(raw: bytes) -> tuple:
    """Head, body text and Content-Encoding of a response; a gzip body is decompressed, as a browser does."""
    import gzip
    head, _, body = raw.partition(b"\r\n\r\n")
    head = head.decode("latin-1")
    m = re.search(r"(?im)^content-encoding:\s*(\S+)\s*$", head)
    encoding = m.group(1).lower() if m else ""
    if encoding == "gzip":
        try:
            body = gzip.decompress(body)
        except (OSError, EOFError) as ex:
            return head, f"<gzip body that does not decompress: {ex}>", encoding
    return head, body.decode("utf-8", "replace"), encoding


def _http_complete(data: bytes) -> bool:
    """A whole HTTP response: the head and Content-Length bytes of body (without Content-Length: never, the
    server ends it by closing)."""
    head, sep, body = data.partition(b"\r\n\r\n")
    if not sep:
        return False
    m = re.search(rb"(?im)^content-length:\s*(\d+)\s*$", head)
    return bool(m) and len(body) >= int(m.group(1))


def _describe(st: dict) -> str:
    if "expect" in st:
        e = st["expect"]
        if "uart" in e:
            return ("no " if e.get("absent") else "") + f"uart /{e['uart']}/" + (
                (" for " if e.get("absent") else " within ") + str(e["within"]) if "within" in e else "")
        if "pwm" in e:
            w = e["pwm"]
            return f"pwm {w['pin']}" + (f" duty {w['duty']}" if "duty" in w else "") + (f" hz {w['hz']}" if "hz" in w else "")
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
        return "analog " + ", ".join(f"{p}={v} V" for p, v in st["analog"].items())
    if "drive" in st:
        return "drive " + ", ".join(f"{p}={v}" for p, v in st["drive"].items())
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
        if "ble" in st["send"]:
            return f"send ble {st['send']['ble']['data']!r}"
        if "espnow" in st["send"]:
            m = st["send"]["espnow"]
            return f"send espnow {m['from']} {m['data']}"
        m = st["send"]["mqtt"]
        return f"send mqtt {m['topic']} {m['payload']}"
    if "set" in st:
        return "set " + ", ".join(f"{p}.{k}={v}" for p, kv in st["set"].items() for k, v in kv.items())
    return str(st)


def run_proof(models: dict) -> dict:
    """What a pass of this run cannot vouch for (plan S3-08b): parts whose model ran lenient (no measurement
    times, no early-read refusals) and parts whose model no scenario with a failing twin has checked
    (simora/proof.py). The verdict stays pass or fail; proven says whether nothing is missing."""
    from .proof import evidence
    ev = evidence()
    lenient = sorted(k for k, m in models.items() if not getattr(m, "strict", True))
    unchecked = sorted(k for k, m in models.items() if m.spec.get("name") not in ev
                       and not (m.spec.get("fidelity") or {}).get("hardware"))
    return {"proven": not lenient and not unchecked, **({"lenient": lenient} if lenient else {}),
            **({"unchecked": {k: models[k].spec.get("name") for k in unchecked}} if unchecked else {})}


def run(scenario: Path, out: Path, exe: str | None = None) -> dict:
    wall = time.time()
    try:
        r = Run(scenario, out, exe)
    except ScenarioError as ex:   # nothing ran: still write a report, so an agent reads one place
        out.mkdir(parents=True, exist_ok=True)
        report = {"simora": __version__, "format": FORMAT, "scenario": str(scenario), "result": "error",
                  "error": str(ex), "problems": ex.problems, "time_virtual_s": 0.0,
                  "time_wall_s": round(time.time() - wall, 2)}
        (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
        return report
    report = {"simora": __version__, "format": FORMAT, "scenario": str(scenario), "result": "error"}
    try:
        r.start()
        steps = r.steps()
        report.update(result="fail" if any(s["result"] == "fail" for s in steps) else "pass", steps=steps)
    except (EngineError, ValueError, KeyError) as ex:
        report.update(error=str(ex))
    finally:
        cpu = {}
        if hasattr(r, "engine"):
            from .engines.cpu import tree_cpu_s
            cpu = {"engine_cpu_s": tree_cpu_s(r.engine.proc.pid), "engine_cpu_setup_s": getattr(r, "cpu_setup", None), "runner_cpu_s": round(time.process_time(), 2)}
            r.engine.close()
        r._read_uart()
        displays = r.save_displays()
        for s in list(r.parts.values()) + list(r.spi_buses.values()) + list(r.services.values()):
            s.close()
        if getattr(r, "udp_net", None):
            r.udp_net.close()
    report.update(engine=getattr(r, "engine_version", None), **({"displays": displays} if displays else {}), board=r.board.get("name"),
                  time_virtual_s=round(r.vt, 3), time_wall_s=round(time.time() - wall, 2),
                  models={m.spec.get("name", k): m.spec.get("version") for k, m in r.models.items()},
                  proof=run_proof(r.models),
                  **({"timing_violations": tv} if (tv := {k: m.dropped for k, m in r.models.items()
                                                          if getattr(m, "dropped", 0)}) else {}),
                  **({"engine_overshoot_max_s": round(r.engine.max_overshoot_s, 6)}
                     if hasattr(getattr(r, "engine", None), "max_overshoot_s") else {}),
                  **cpu, **({"realtime_lag_max_s": round(r.rt_lag, 3)} if getattr(r, "realtime", False) else {}),
                  uart_tail=[l for _, l in r.uart[-5:]],
                  **({"pins": [{"at_s": at, "pin": p, "level": lv} for p, lv, at, _ in r.pin_events[-50:]]}
                     if r.pin_events else {}),
                  **({"services": {"http": r.services["http"].requests[-20:] if "http" in r.services else [],
                                   "mqtt": r.services["mqtt"].messages[-20:] if "mqtt" in r.services else [],
                                   **({"sntp": r.services["sntp"].requests[-20:]} if "sntp" in r.services else {}),
                                   **({"dns": r.services["dns"].queries[-20:]} if "dns" in r.services else {}),
                                   **({"espnow": r.services["espnow"].packets[-20:]} if "espnow" in r.services else {}),
                                   **({"can": r.services["can"].frames[-40:]} if "can" in r.services else {}),
                                   **({"modbus": r.services["modbus"].events[-30:],
                                       "modbus_wire": [" ".join(w) for w in r.services["modbus"].wire[-40:]]}
                                      if "modbus" in r.services else {}),
                                   **({"modem": r.services["modem"].events[-60:]} if "modem" in r.services else {}),
                                   **({"ble": r.services["ble"].events[-30:],
                                       "ble_hci_commands": [f"{t} {op:04x}" for t, op in r.services["ble"].commands[-40:]]}
                                      if "ble" in r.services else {})}}
                     if r.services else {}))
    with open(out / "trace.log", "w") as f:
        for p, lv, at, _ in r.pin_events:
            f.write(f"{at:8.3f} {'gpio':10s} {p} = {lv}\n")
        for name, s in r.parts.items():
            for at, line in s.trace:
                f.write(f"{at:8.3f} {name:10s} {line}\n")
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report
