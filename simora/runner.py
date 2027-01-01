# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Scenario runner: firmware + board + timeline of stimuli and expectations -> report.json.

Virtual time advances in small slices (QUANTUM) through the engine's monitor, so each expectation is
checked against what the firmware printed or put on the bus by a given virtual time. The device models
run in this process; a `set` step changes a model input between two slices.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

from . import __version__
from .check import FORMAT, check
from .faults import HOLD, mode_of
from .flashfill import FlashFill
from .flashwear import FlashWear, life_text
from .battery import Battery
from .battery import judge as judge_battery
from .coverage import judge as judge_coverage
from .heap import FROM_S, Heap
from .heap import judge as judge_heap
from .stacks import judge as judge_stacks
from .stacks import look as look_at_stacks
from .powertime import PowerTime, judge as judge_power
from .services.ble import NUS_RX
from .engines import espemu, qemu, renode
from .engines.renode import EngineError
from .elfsym import radio_note
from .faults import fail
from .i2cmux import ChildPart
from .devicehttp import DeviceRequests, _http_complete, _http_parts, _ws_session  # noqa: F401 (used by live, app, tests)
from .pinscan import restarts
from .runexpect import Expectations
from .runstart import BoardSetup, PinPart  # noqa: F401
from .runtext import _describe
from .runutil import QUANTUM, seconds
from .signals import Signal

ENGINES = {"renode": (renode.Renode, renode.default_exe), "qemu": (qemu.Qemu, qemu.default_exe),
           "esp-emu": (espemu.EspEmu, espemu.default_exe)}


HOPELESS = 200   # restarts of the chip within one step after which nothing else will come: each costs Renode tens of ms of computer time


class ScenarioError(ValueError):
    def __init__(self, problems: list):
        super().__init__(f"{len(problems)} problem(s) in the scenario: " + "; ".join(problems))
        self.problems = problems


class Run(BoardSetup, Expectations, DeviceRequests):
    late = 0.0   # how long after the start of the scenario the board gets its power
    def __init__(self, scenario: Path, out: Path, exe: str | None = None):
        out = out.resolve()   # the engines run in folders of their own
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
        self.vt = self.t0 = self.late = seconds(os.environ.get("SIMORA_LATE") or 0)   # t0: when the engine was powered up (a power cut starts a new one); --late: not at once
        self._boots, self._outside = 1, {}   # pin -> ("drive", level) or ("analog", volts) from the steps
        # realtime: virtual time follows the wall clock, as in an interactive session (S3-01); the runner
        # waits after each slice; realtime_lag_max_s records how far the engine fell behind the wall clock.
        self.realtime, self.rt0, self.rt_lag = bool(self.board.get("realtime")), None, 0.0
        self.timeout = seconds(self.sc.get("timeout", "10s"))
        self.flash = FlashWear(self.board)
        self.power = PowerTime()
        want = self.sc.get("battery")
        self.battery = Battery(want, self.board, seconds(want.get("from", 0))) if want else None
        want = self.sc.get("heap")
        self.heap = Heap(self.base / self.sc["firmware"], want, seconds((want or {}).get("from", FROM_S)))
        self.fill = FlashFill(self.board, self.sc.get("flash_store")) if self.sc.get("flash_years") else None   # pictures of the flash cost time
        self.radio = radio_note(self.base / self.sc["firmware"], kind)
        self.source_root = None   # the folder that the firmware's line numbers are relative to, when it is not beside the firmware
        self.coverage = None   # simora/coverage.py, when the scenario or --coverage asks (runstart.py)
        self.uart, self._uart_off = [], 0   # (virtual seconds, line)
        self._timed, self._late_times = set(), 0   # the lines whose time is their own, not that of the end of a slice; lines whose time has yet to come
        self.uart_path = out / "uart.log"
        self.parts, self.models, self.services, self.spi_buses = {}, {}, {}, {}
        self._pins_from = 0
        self.pin_events, self.pin_level = [], {}   # (pin, level, at_s, previous level or None)
        steps = self.sc.get("steps", [])
        self.watch = list(dict.fromkeys(st["expect"][k]["name" if k == "pin" else "pin"] for st in steps
                                        for k in ("pin", "pwm", "ws2812") if k in st.get("expect", {})))
        self.dac_events = []   # (pin, mV, at_s) of the DAC outputs
        self.pwm_events = []   # (pin, duty %, Hz, at_s) with pwm_summary (QEMU LEDC)
        self.wired = [(p["name"], line, pin) for p in self.board.get("parts", [])
                      for line, pin in p.get("lines", {}).items()]   # model line -> board pin
        self.pin_parts = [(p["name"], p.get("pin") or p.get("pins")) for p in self.board.get("parts", []) if p["bus"] == "pin"]
        self.uses_pins = bool(self.pin_parts) or any(p["bus"] in ("i2c", "spi") for p in self.board.get("parts", [])) or bool(self.watch) or any("drive" in st or "analog" in st or any(mode_of(f) in HOLD for f in st.get("fault", {}).values()) or "dac" in st.get("expect", {}) for st in steps) or bool(self.wired) or "de" in (self.sc.get("services", {}).get("modbus") or {})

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

    # --- power (phase 16/04) ---
    def parts_start(self):
        """The engine that connects to the parts counts its time from now on."""
        for srv in [*self.parts.values(), *self.spi_buses.values()]:
            (srv.server if isinstance(srv, ChildPart) else srv).start_s = self.t0

    @property
    def powered(self) -> float:
        """How long the board has had power."""
        return self.vt - self.late

    def power_cycle(self):
        """The board loses its power and gets it back at once: a new engine with the flash as the old one left it. RAM,
        registers and the RTC domain start from power-up, and so do the parts (EEPROM, cards and batteries keep theirs);
        inputs, driven pins and services are the world around the board and stay."""
        self._read_uart()
        with open(self.uart_path, "rb") as f:   # a line the cut broke off
            f.seek(self._uart_off)
            if rest := f.read().decode(errors="replace").strip():
                self.uart.append((round(self.vt, 3), rest))
        self._uart_carry, self._late_times = b"", 0
        self.power.engine_ends(self.engine)
        if self.coverage:
            self.coverage.engine_ends(self.engine)
        self.cut_notes = [n for n in self.setup_notes() if n not in getattr(self, "cut_notes", [])] + getattr(self, "cut_notes", [])   # that engine's log ends here
        kept = self.engine.cut_power(self.out / "flash-kept")
        for name, m in self.models.items():
            with self.parts[name].lock:
                m.power_cycle()
                if getattr(m, "fault", "") in HOLD:   # a part without power holds nothing
                    m.fault = "none"
                if hasattr(self.parts[name], "driven_high"):   # an SPI part: nothing selects it yet
                    self.parts[name].driven_high = self.parts[name].selected = False
        self._boots += 1
        self.uart_path, self._uart_off, self.t0 = self.out / f"uart.{self._boots}.log", 0, self.vt
        self.parts_start()
        self.pin_level, self._pins_from = {}, len(self.pin_events)   # what a pin was before the cut says nothing now
        self.flash.path = None   # the new engine's log starts again, perhaps as long as the old one
        self.start_engine(kept)
        for pin in self._outside:
            self._put_outside(pin)

    def supply(self, volts: float):
        """The chip's VDD from now on."""
        self._outside["VDD"] = ("supply", volts)
        self._put_outside("VDD")

    def usb(self, state: str):
        """The cable of the chip's USB serial unit: plugged, closed (a computer whose port is not open) or unplugged."""
        self._outside["USB"] = ("usb", state)
        self._put_outside("USB")

    def _put_outside(self, pin: str):
        kind, v = self._outside[pin]
        if kind == "follow":        # it began in the run's time, the engine counts from its own start
            self.engine.follow(pin, v[0], v[1] - self.t0)
        else:
            getattr(self.engine, kind)(pin, v)

    def cut_at_erase(self, n: int, within: float) -> bool:
        """The power goes at the end of the n-th flash erase from now (Renode) or up to 2 ms after it (QEMU); False, and no cut: none came."""
        before, until, exact = self.flash.total(), self.vt + within, hasattr(self.engine, "arm_erase")
        if exact:
            self.engine.arm_erase(self.out / "flash-at-erase", n)
        while self.flash.total() < before + n:
            if self.vt >= until:
                return False
            self.advance(0.01 if exact else 0.002)
        self.power_cycle()
        return True

    def _schedule(self, after: int) -> set:
        """Timed drives of the steps after number `after` go to an engine that can take them ahead; their numbers."""
        done = set()
        if getattr(self.engine, "schedules_inputs", False):
            for n, st in enumerate(self.sc.get("steps", []), 1):
                if n > after and "power" in st:   # what follows a cut goes to the next engine
                    break
                if n > after and "drive" in st and "at" in st:
                    for pin, level in st["drive"].items():
                        self.engine.drive(pin, level, at=seconds(st["at"]) - self.t0)
                    self._outside.update({pin: ("drive", level) for pin, level in st["drive"].items()})
                    done.add(n)
        return done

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
        times = self.engine.line_times() if hasattr(getattr(self, "engine", None), "line_times") else []
        times, self._late_times = times[self._late_times:], max(0, self._late_times - len(times))   # those of lines read before their time was there
        data, self._uart_carry = getattr(self, "_uart_carry", b"") + data[: nl + 1], b""
        for i, piece in enumerate(data.split(b"\n")[:-1]):   # a newline has a time; other line ends within the piece share it
            at = round(self.t0 + times[i], 9) if i < len(times) else None
            self._late_times += at is None and hasattr(getattr(self, "engine", None), "line_times")
            for line in (piece + b"\n").decode(errors="replace").splitlines():
                if at is not None:
                    self._timed.add(len(self.uart))
                self.uart.append((round(self.vt, 3) if at is None else at, line.rstrip("\r")))

    def _fine(self, span: float):
        """esp-emulator tells the time of a line by stopping often: every ms, or in steps of a 10,000th of a long wait."""
        if hasattr(self.engine, "fine_s"):
            self.engine.fine_s = max(0.001, span / 10000)

    def stacks(self) -> list | None:
        """How deep each stack went since power-up (simora/stacks.py)."""
        return look_at_stacks(self.base / self.sc["firmware"], self.engine)

    def advance(self, dt: float):
        if getattr(self, "cpu_setup", None) is None:   # engine CPU spent before the first slice: start-up
            from .engines.cpu import tree_cpu_s
            self.cpu_setup = tree_cpu_s(self.engine.proc.pid)
            if self.battery:
                self.battery.attach(self.models)
        while dt > 1e-9:
            d = min(QUANTUM, dt)
            if plans := [at - self.vt for part, line, _ in self.wired if (at := self.models[part].next_change(line))]:
                d = min(d, max(min(plans), 0.002))   # a line of a model changes there (a packet arrives, a conversion ends)
            self.engine.run_for(d)
            self.vt = self.t0 + self.engine.now   # the engine's own clock (QEMU stops a little after the slice)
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
            self.flash.poll(getattr(self.engine, "_log_path", None) or getattr(getattr(self.engine, "log", None), "name", None), self.vt)
            if self.fill and self.fill.due(self.vt) and hasattr(self.engine, "flash_bytes"):
                self.fill.sample(self.vt, self.engine.flash_bytes(self.out))
            self._read_pins()
            self._drive_lines()
            self.heap.sample(self.engine, self.vt, self.t0)
            if self.battery:
                self.battery.slice(self.power, self.engine, self.models, self.powered)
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
        for part, m in self.models.items():   # models that follow time (an RTC) read the clock here
            m.now = self.vt
            if m.signals:
                with self.parts[part].lock:
                    if m.follow():
                        self.parts[part].dirty = True   # a part on a pin: its next frame
        if hasattr(self.engine, "read_violations"):   # 1-Wire slots that were neither a 1 nor a 0
            for pin, at in self.engine.read_violations():
                for part, ppin in self.pin_parts:
                    if ppin == pin:
                        self.models[part].dropped = getattr(self.models[part], "dropped", 0) + 1
        if hasattr(self.engine, "read_waves"):   # a frame went out: the sensor measures for the next read
            for pin, at in self.engine.read_waves():
                at += self.t0
                for part, ppin in self.pin_parts:
                    if ppin == pin and hasattr(self.models[part], "frame_sent"):
                        with self.parts[part].lock:
                            self.models[part].frame_sent(at)
                            self.parts[part].dirty = True
        for part, pin in self.pin_parts:   # an input changed: the next frame carries the new value
            if self.parts[part].dirty:
                self._arm(part, pin)
        for tick in (False, True):
            for part in dict.fromkeys(p for p, _, _ in self.wired):   # once for each part: it tells a change only once
                with self.parts[part].lock:
                    if tick:
                        self.models[part].tick()
                    changes = dict(self.models[part].line_changes())
                for p, line, pin in self.wired:
                    if p == part and line in changes:
                        self.engine.drive(pin, changes[line])

    def _read_pins(self):
        if not self.uses_pins:
            return
        for pin, level, t in self.engine.read_gpio():
            t += self.t0
            prev = self.pin_level.get(pin)
            self.pin_level[pin] = level
            self.pin_events.append((pin, level, round(t, 9), prev))   # ns: WS2812 bits are 0.3 / 0.9 us
        if hasattr(self.engine, "read_dac"):
            self.dac_events += [(p, mv, round(self.t0 + t, 9)) for p, mv, t in self.engine.read_dac()]
        if hasattr(self.engine, "read_pwm"):
            self.pwm_events += [(p, round(d, 2), round(hz, 2), round(self.t0 + t, 9)) for p, d, hz, t in self.engine.read_pwm()]

    # --- setup ---
    def save_displays(self) -> dict:
        out = {}
        for name, m in self.models.items():
            if hasattr(m, "png"):
                m.png(self.out / f"{name}.png")
                out[name] = {"png": f"{name}.png", "width": m.w, "height": m.mux, "on": m.on,
                             "lit": m.lit(), "sha256": m.bitmap_sha256()}
        return out

    # --- steps ---

    def steps(self) -> list:
        results, failed = [], False
        # Timed inputs go to an engine that can schedule them before anything runs: they then land at
        # exactly their time, however late the engine stops after a slice (QEMU: up to ~95 ms when idle).
        pre = self._schedule(0)
        for n, st in enumerate(self.sc.get("steps", []), 1):
            r = {"n": n}
            after, self._uart_at = getattr(self, "_uart_at", None), None   # the line behind the one that the step before found
            met, self._met = getattr(self, "_met", None), None   # the exact time of the line or the pin's change that the step before found
            if failed:
                r.update(step=_describe(st), result="skipped")
                results.append(r)
                continue
            scheduled = n in pre
            if "at" in st or "after" in st:
                target = seconds(st["at"]) if "at" in st else (self.vt if met is None else met) + seconds(st["after"])
                if target > self.vt + 1e-6:
                    self._fine(target - self.vt)
                    self.advance(target - self.vt)
            if "analog" in st:
                for pin, volts in st["analog"].items():
                    self._outside[pin] = ("follow", (Signal(volts, self.base), self.vt)) if isinstance(volts, dict) else ("analog", volts)
                    self._put_outside(pin)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "supply" in st:
                self.supply(st["supply"])
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "usb" in st:
                self.usb(st["usb"])
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "drive" in st:
                for pin, level in ({} if scheduled else st["drive"]).items():
                    self.engine.drive(pin, level)
                self._outside.update({pin: ("drive", level) for pin, level in st["drive"].items()})
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "power" in st:
                t0 = time.time()
                self.power_cycle()
                pre |= self._schedule(n)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3), wall_s=round(time.time() - t0, 2))
            if "fault" in st:
                for part, mode in st["fault"].items():
                    fail(self, part, mode)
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
                if "serial" in st["send"]:
                    self.engine.type(st["send"]["serial"].encode())
                elif "line" in st["send"]:
                    self.engine.line(**st["send"]["line"])
                elif "lora" in st["send"]:
                    self.services["lora"].send(st["send"]["lora"])
                elif "mqtt" in st["send"]:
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
                        self.parts[part].set_input(k, Signal(v, self.base) if isinstance(v, dict) else v)
                r.update(step=_describe(st), result="done", at_s=round(self.vt, 3))
            if "expect" in st:
                e = st["expect"]
                # A change of a pin and a line of the console have their own time: the window of the next step begins there. Of other things only the slice is known, and it begins at its end.
                exact = met is not None and set(st) == {"expect"}
                start = self._start = met if exact else self.vt if self.vt > self.late else 0.0
                within = seconds(e.get("within", self.timeout - start))
                end = min(start + within, self.timeout)
                self._fine(within)
                pool = {"uart": self.uart, "http": getattr(self.services.get("http"), "requests", []),
                        "mqtt": getattr(self.services.get("mqtt"), "messages", []), "pin": self.pin_events,
                        "espnow": getattr(self.services.get("espnow"), "packets", []),
                        "lora": self.services["lora"].received() if "lora" in self.services else [],
                        "ble": getattr(self.services.get("ble"), "events", []),
                        "modbus": getattr(self.services.get("modbus"), "events", []),
                        "gps": getattr(self.services.get("gps"), "events", []),
                        "modem": getattr(self.services.get("modem"), "events", []),
                        "can": getattr(self.services.get("can"), "frames", [])}
                kind = next((k for k in pool if k in e), "pin" if "pwm" in e or "ws2812" in e or "dac" in e else "uart")
                mark = len(pool[kind]) if e.get("new", True) else 0
                if kind == "uart" and "uart" in e and e.get("new", True) and after is not None and not {"at", "after"} & set(st):
                    mark = after   # lines that came in one burst are found by steps in a row
                self._uart_mark = mark
                self._pin_until = end   # for what is looked at over a stretch of time: pwm, ws2812, dac
                self._pin_since = 0.0 if not e.get("new", True) else start + 2e-9 if exact and kind == "pin" else self.vt   # behind the change that was found
                tmark = {k: len(s.trace) for k, s in self.parts.items()}
                tm = tmark.get((e.get("i2c") or e.get("spi") or {}).get("device"), 0)
                starts = restarts(self)
                absent = e.get("absent", False)   # uart and pwm (schema): no such line or signal for the whole 'within'
                while True:
                    ok, detail = self._expect(e, mark, tm)
                    at = detail.pop("t", None) if ok else None
                    if absent and ok and (at is None or at <= end + 1e-9):
                        r.update(step=_describe(st), result="fail", at_s=detail["at_s"], seen=[detail["line"]],
                                 hint=("the signal" if "pwm" in e else "the line") + " came although the step expects it not to")
                        failed = True
                        break
                    if absent and self.vt >= end - 1e-9:
                        r.update(step=_describe(st), result="pass" if self.vt - start >= within - 1e-9 else "fail",
                                 at_s=round(self.vt, 3))
                        failed = failed or r["result"] == "fail"
                        break
                    if at is not None and at > end + 1e-9:
                        r.update(step=_describe(st), result="fail", at_s=detail["at_s"], seen=[detail["line"]],
                                 hint=f"it came {1000 * (at - end):.3g} ms after the window, which began at {start:.4f} s")
                        failed = True
                        break
                    if ok:
                        self._met = None if at is None else max(at, start)
                        r.update(step=_describe(st), result="pass", **detail)
                        if "within" in e:
                            r.update(window_s=within, took_s=round(max((self.vt if at is None else at) - start, 0), 6))
                        break
                    again = restarts(self) - starts
                    if self.vt >= end - 1e-9 or again >= HOPELESS and not absent:
                        seen = ([l for _, l in self.uart[mark:]][-5:] if kind == "uart" else [])
                        r.update(step=_describe(st), result="fail", at_s=round(self.vt, 3),
                                 seen=seen, hint=(f"the chip started again {again} times in {self.vt - start:.2g} s, so the rest of the window was not waited for; " if again >= HOPELESS else "") + self._hint(e))
                        failed = True
                        break
                    self.advance(min(QUANTUM, max(math.ceil((end - self.vt) * 1e6), 1) / 1e6))   # whole microseconds, as Renode takes them
            results.append(r)
        return results


def run_proof(models: dict) -> dict:
    """What a pass of this run cannot vouch for (plan S3-08b): parts whose model ran lenient (no measurement
    times, no early-read refusals) and parts whose model no scenario with a failing twin has checked
    (simora/proof.py). The verdict stays pass or fail; proven says whether nothing is missing."""
    from .proof import evidence
    ev = evidence() if models else {}   # reads every scenario: not for a run without models
    lenient = sorted(k for k, m in models.items() if not getattr(m, "strict", True))
    early = sorted(k for k, m in models.items() if getattr(m, "told", None))   # board.timing: warn let them pass
    unchecked = sorted(k for k, m in models.items() if m.spec.get("name") not in ev
                       and not (m.spec.get("fidelity") or {}).get("hardware"))
    return {"proven": not lenient and not unchecked and not early, **({"lenient": lenient} if lenient else {}), **({"too_early": early} if early else {}),
            **({"unchecked": {k: models[k].spec.get("name") for k in unchecked}} if unchecked else {})}


def judge_flash(r, want: float, fill: dict | None, report: dict):
    """`flash_years`: from the erases when the run saw enough of them, else from the bytes written (simora/flashfill.py)."""
    if fill:
        report["flash_fill"] = fill
    if "life_years" in (r.flash.summary(r.vt) or {}).get("worst", {}):
        why = r.flash.note(r.vt, want)
    elif not fill:
        report["flash_life"] = "not known: " + ("no sector was erased three times in this run, and it did not save three times" if r.fill.esp or r.fill.store else
                                                "no sector was erased three times in this run; with flash_store, the size in bytes of the area the app saves in, the bytes written tell")
        return
    else:
        why = "" if fill["life_years"] >= want else (f"the firmware writes {fill['bytes_per_day']:,} bytes a day into {fill['store']} ({fill['size']:,} bytes): "
                                                     f"at this pace it is worn out after {life_text(fill['life_years'])} ({r.fill.cycles:,} cycles, data sheet)")
    if why:
        report.update(result="fail", flash_life=f"{why}; the scenario asks for {life_text(want)}")


def run(scenario: Path, out: Path, exe: str | None = None) -> dict:
    wall = time.time()
    try:
        r = Run(scenario, out, exe)
        if r.radio:   # before the run: such a firmware can take minutes to fail
            print(f"note: {r.radio}", file=sys.stderr, flush=True)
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
        if r.fill and not hasattr(r.engine, "flash_bytes"):
            r.fill.sample(0, {0: r.engine._image.read_bytes()})
        steps = r.steps()
        report.update(result="fail" if any(s["result"] == "fail" for s in steps) else "pass", steps=steps)
        want = r.sc.get("flash_years")
        if want and hasattr(r.engine, "flash_bytes"):
            r.fill.sample(r.vt, r.engine.flash_bytes(r.out))
            judge_flash(r, want, r.fill.life(r.vt), report)
        if pt := r.power.summary(r.engine, r.powered):
            report["power_time"] = pt
        if clock := getattr(r.engine, "stm32_clock", lambda: None)():
            report["clock"] = clock
        if (want := r.sc.get("power_time")) and not r.late and (why := judge_power(want, pt, r.powered)):
            report.update(result="fail", power_wrong=why)
        if stacks := r.stacks():
            report["stacks"] = stacks
        if (want := r.sc.get("stacks")) and (why := judge_stacks(want, stacks)):
            report.update(result="fail", stack_wrong=why)
        if r.coverage:
            report["coverage"] = r.coverage.report(r.engine)
            if why := judge_coverage(r.coverage.want, report["coverage"]):
                report.update(result="fail", coverage_wrong=why)
        if heap := r.heap.report():
            report["heap"] = heap
        if (want := r.sc.get("heap")) and (why := judge_heap(want, heap)):
            report.update(result="fail", heap_wrong=why)
        if r.battery:
            if e := r.battery.report(r.power, r.engine, r.models, r.powered):
                report["battery"] = e
            if r.late:
                pass   # shares of a run that had less time than the scenario means say nothing
            elif why := judge_battery(r.battery.want, e) if e else "the engine did not tell how long the chip slept, or the run ended before `from`":
                report.update(result="fail", battery_wrong=why)
    except (EngineError, ValueError, KeyError) as ex:
        report.update(error=str(ex))
    finally:
        cpu = {}
        if hasattr(r, "engine"):
            from .engines.cpu import tree_cpu_s
            cpu = {"engine_cpu_s": tree_cpu_s(r.engine.proc.pid), "engine_cpu_setup_s": getattr(r, "cpu_setup", None), "runner_cpu_s": round(time.process_time(), 2)}
            if getattr(r, "fill", None) and report["result"] != "error" and not hasattr(r.engine, "flash_bytes"):   # esp-emulator: its flash when it ends
                r.fill.sample(r.vt, {0: r.engine.cut_power(out / "flash-end").read_bytes()})
                judge_flash(r, r.sc["flash_years"], r.fill.whole_run(r.vt), report)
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
                  **({"too_early": te} if hasattr(r, "timing_notes") and (te := r.timing_notes()) else {}),
                  **({"early_reads": er} if (er := {k: m.early for k, m in r.models.items() if getattr(m, "early", "")}) else {}),
                  **({"spi_clock": sc} if (sc := {p.name: {"hz": p.top_hz, **({"max_hz": int(p.model.spi_max_hz)} if p.model.spi_max_hz else {})}
                                                  for srv in getattr(r, "spi_buses", {}).values() for p in srv.by_cs.values() if p.top_hz}) else {}),
                  **({"i2c_clock": ic} if (ic := {n: {"hz": p.top_hz, **({"max_hz": int(p.model.i2c_max_hz)} if p.model.i2c_max_hz else {})}
                                                  for n, p in r.parts.items() if hasattr(p, "address") and getattr(p, "top_hz", 0) and hasattr(p.model, "i2c_max_hz")}) else {}),
                  **({"flash_wear": fw} if hasattr(r, "flash") and (fw := r.flash.summary(r.vt)) else {}),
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
                                   **({"lora": r.services["lora"].log()[-40:]} if "lora" in r.services else {}),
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
