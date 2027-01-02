# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Board set-up of a run: models, bus servers, services and the engine (a part of runner.Run)."""
import os
import sys
import threading
from pathlib import Path

from . import model
from .bridge import I2cWires, ModelServer, SpiBusServer
from .coverage import Coverage
from .runutil import clock_ms, free_port
from .signals import Signal
from .services import GUEST_IP, GUEST_PORTS
from .services.http import HttpStub
from .services.ble import BleController
from .services.gps import GpsReceiver
from .services.cellmodem import QuectelModem
from .services.lora import LoraAir
from .services.modbus import ModbusBus
from .services.can import CanBus
from .services.espnow import EspNowService
from .services.mqtt import MqttBroker
from .services.udp import DhcpServer, DnsServer, SntpServer, UdpHandlers, UdpNet
from .engines.renode import EngineError
from .numicro import hand_bus, on_i2c
from .secondaddr import serve as second_addresses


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


class BoardSetup:
    def start(self):
        clock = lambda: round(self.vt, 3)   # noqa: E731
        spi, wires, muxed = {}, {}, []
        for p in self.board.get("parts", []):
            m = model.load(p["model"])
            m.strict, m.warn = not self.board.get("lenient", False), self.board.get("timing") == "warn"
            for k, v in (p.get("set") or {}).items():
                m.set_input(k, Signal(v, self.base) if isinstance(v, dict) else v)
            self.models[p["name"]] = m
            if p["bus"] == "pin":   # single-wire sensor: the engine plays its frame (arm_wave), no bus server
                self.parts[p["name"]] = PinPart(m)
            elif p["bus"].startswith(("spi", "qspi", "lpspi", "usci", "sercom")) and not on_i2c(p):   # one server per SPI bus, devices told apart by chip select
                bus = p["bus"]
                if bus == "spi":   # wires that the firmware drives by hand: parts with the same clock and data pins share a bus
                    bus = hand_bus(p)
                    wires[bus] = p["pins"]
                spi.setdefault(bus, []).append((p["name"], p["cs"], m))
                if p.get("dc"):   # data/command pin of a display controller: its level goes to the model
                    m.dc_pin = p["dc"]
            elif p.get("mux"):   # behind a TCA9548A: routed below, once every model is loaded
                muxed.append(p)
            else:
                self.parts[p["name"]] = ModelServer(m, p["address"], clock)
        if muxed:
            from .i2cmux import serve
            self.parts.update(serve(muxed, self.models, clock, ModelServer))
        seconds = second_addresses(self.board, self.models, self.parts, clock, ModelServer)   # entries beside the board's parts
        self.parts.update(seconds)
        self._engine_board = dict(self.board, parts=self.board["parts"] + [s.entry for s in seconds.values()]) if seconds else self.board
        hand = {}   # I2C on two pins that the firmware drives by hand: one I2cWires for each pair, its parts by address
        for p in self._engine_board.get("parts", []):
            if p["bus"] == "i2c":
                srv = self.parts[p["name"]].server if p.get("mux") else self.parts[p["name"]]
                if hand_bus(p) not in hand:
                    hand[hand_bus(p)] = I2cWires(p["pins"])
                srv.wires = hand[hand_bus(p)]
                srv.wires.parts[p["address"]] = srv
        self.i2c_wires = list(hand.values())
        for bus, devs in spi.items():
            self.spi_buses[bus] = srv = SpiBusServer(devs, clock)
            srv.wires = wires.get(bus)
            for part in srv.by_cs.values():
                part.on_wires = bool(srv.wires)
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
        if "lora" in svc:
            self.services["lora"] = LoraAir(clock, svc["lora"])
            for m in self.models.values():
                if hasattr(m, "attach_air"):
                    self.services["lora"].attach(m)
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
            self.served[port] = free_port()
        for m in netparts:   # an Ethernet part takes the requests to the device itself (no QEMU hostfwd)
            if hasattr(m, "attach_serve"):
                m.attach_serve(self.served)
        firmware = (self.base / self.sc["firmware"]).resolve()
        if not firmware.exists():
            raise EngineError(f"firmware not found: {firmware} (build it first)")
        if self.uart_path.exists():
            self.uart_path.unlink()
        extra = {"watch": self.watch, "spi": self.spi_buses}
        if waves := sorted({pin for st in self.sc.get("steps") or [] for pin, v in st.get("drive", {}).items() if isinstance(v, dict)}):
            extra["waves"] = waves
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
        elif self.board.get("engine") == "esp-emu":
            if self.board.get("network") == "user":
                extra["udp"] = self.udp_net
            if "ble" in self.services:
                extra["ble"] = self.services["ble"]
        self._engine_args = {"forwards": forwards, "hostfwd": [(h, g) for g, h in self.served.items()], **extra}
        self._firmware = firmware
        if "coverage" in self.sc or os.environ.get("SIMORA_COVERAGE"):
            if not hasattr(self.engine_cls, "code_run"):
                raise EngineError("coverage: not on esp-emulator, which does not tell what runs")
            self.coverage = Coverage(firmware, self.sc.get("coverage"), self.source_root)
            self._engine_args["functions"] = self.coverage
        self.parts_start()
        self.start_engine()

    def start_engine(self, kept=None):
        """The engine, and everything around the chip connected to it; kept: the flash after a power cut."""
        clock = None if kept else self.sc.get("clock")   # after a power cut it starts at 0
        name = self.board.get("engine")
        if clock and name == "esp-emu":
            raise EngineError("clock: not on esp-emu boards (docs/limits.md)")
        if not clock and not kept and (turn := os.environ.get("SIMORA_CLOCK")):   # every scenario of a run: SIMORA_CLOCK=2s bash scripts/scenarios.sh net_mqtt
            if name == "esp-emu":
                print("SIMORA_CLOCK has no effect here: not on esp-emu boards", file=sys.stderr)
            else:
                clock = {"millis_turns_in": turn}
        if clock and name == "qemu":   # what the chip's own counter starts with
            self._engine_args["timer_start_ms"] = clock_ms(clock)
        else:
            self._engine_args.pop("timer_start_ms", None)
        self.engine = self.engine_cls(self.exe, self._engine_board, self._firmware, self.parts, self.uart_path, self.out,
                                      **self._engine_args, **({"kept": kept} if kept else {}))
        self.engine_version = self.engine.version
        if clock and name == "renode":   # the firmware's variables, when main() begins
            self.engine.set_clock(self._firmware, clock_ms(clock))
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
                self._kp_slot = {} if g["name"] in getattr(self, "_kp_slot", {}) else getattr(self, "_kp_slot", {})
                if len(self._kp_slot) >= 2:
                    raise EngineError(f"{g['name']}: at most two keypads")
                self._kp_slot[g["name"]] = len(self._kp_slot)
                rows = [g["pins"][r] for r in sorted(g["pins"]) if r.startswith("r")]
                cols = [g["pins"][c] for c in sorted(g["pins"]) if c.startswith("c")]
                self.engine.arm_keypad(self._kp_slot[g["name"]], rows, cols, 0)
            if g.get("type") in ("amux16", "amux8"):  # an analog multiplexer: every channel at 0 V
                if not hasattr(self.engine, "arm_amux"):
                    raise EngineError(f"{g['name']}: the analog multiplexer needs the QEMU or Renode engine")
                self._am_slot = {} if g["name"] in getattr(self, "_am_slot", {}) else getattr(self, "_am_slot", {})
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
                self.models[part].lines_late = getattr(self.engine, "lines_late", False)
                if hasattr(srv, "line_pins") and not getattr(srv, "on_wires", False) and not getattr(srv, "wires", None):   # (on wires the runner's loop drives it)
                    srv.line_pins[line] = self.engine.line_id(pin)
