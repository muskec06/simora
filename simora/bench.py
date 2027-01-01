# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""One browser connection: its build, its live session and the assistant's tools on them."""
import asyncio
import re
import threading
import time
from pathlib import Path

import yaml


from .build import BASE, EXACT, BuildPool
from .coverage import spans_of
from .engines import espemu
from .engines.renode import EngineError
from .live import LiveSession
from .appboards import BOARDS, BOARD_PINS, DEFAULT_PARTS, TEMPLATES
from .appparts import resolve_parts
from .stacks import narrow
from .appsession import session_spec, no_can, bus_pins, bus_taken, check_engine, server_port, session_file, wants_ble, wants_buses, wants_network, wants_update, write_project

TIMING = ("strict", "warn")   # board.timing (model.too_early)


def prepare(board_id: str, files: dict | None, wiring: dict, engine: bool = True) -> dict:
    """What a build of these files needs: the build environment and the files with include/pins.h; ValueError or
    EngineError with the reason when the board cannot run them."""
    files = dict(files or {})
    if engine and BOARDS[board_id]["board"]["engine"] == "esp-emu":   # installed by the user: say so before a build
        espemu.default_exe()
    check_engine(board_id, files, wiring)
    net, ble = wants_network(board_id, files, wiring["bus"]), wants_ble(board_id, files)
    extra = bus_pins(board_id, files, bus_taken(board_id, wiring, files))
    files["include/pins.h"] = wiring["pins_h"].replace("}  // namespace pins", "\n".join(extra + ["}  // namespace pins"]), 1) \
        if extra else wiring["pins_h"]
    ota = wants_update(board_id, files)
    if ota and ble:
        raise ValueError("an app with both Bluetooth and updates over the air has no build here yet: leave one out")
    return {"files": files, "net": net, "ble": ble, "ota": ota, "buses": wants_buses(board_id, files),
            "env": BOARDS[board_id]["env"] + ("_ble" if ble else "_ota" if ota else "")}


class Bench:
    """One browser connection: its build, its live session, its assistant. The page's messages and the
    assistant's tools use the same methods, so the model can do only what the user can."""

    def __init__(self, out: Path, pool: BuildPool, put, own=None):
        self.own = own   # ownproject.OwnProject: this server shows the user's own project, not the workbench's
        # absolute: the session file names its firmware relative to itself, and a relative work folder (simora
        # eval's default --out eval-results) made it point into a folder that does not exist ("not built")
        self.out, self.pool, self.put = Path(out).resolve(), pool, put
        self.sess = self.thread = None
        self.busy = asyncio.Lock()
        self.timing = "strict"   # board.timing of its sessions; the page starts with "warn" (app.py)

    def set_timing(self, mode: str):
        """strict or warn, at once in a session that runs."""
        if mode not in TIMING:
            raise ValueError(f"timing: {mode!r} (known: {', '.join(TIMING)})")
        self.timing = mode
        if self.sess:
            self.sess.timing(mode)

    async def stop_session(self):
        if self.sess:
            self.sess.stop()
            await asyncio.to_thread(self.thread.join, 30)
            self.sess = self.thread = None

    async def run_own(self, parts: list | None, watch=None, inputs: list | None = None, net: dict | None = None) -> dict:
        """The user's own project (`simora app --project`): built by itself, a copy of its firmware run with the page's parts. net: ssid, password and port, as
        the firmware has them."""
        from .init import Stop
        from .ownproject import build_errors, take_firmware
        async with self.busy:
            await self.stop_session()
            board_id, parts = self.own.board, parts or []
            self.put({"t": "build", "state": "running", "board": board_id})
            t0, done = time.monotonic(), {"t": "build", "state": "done", "size": [], "compiled": 0, "own": True, "log_tail": [], "errors": []}
            try:
                p = await asyncio.to_thread(self.own.look)
                firmware = take_firmware(p["elf"], self.out / "firmware")
                copy = dict(p, elf=firmware)
                await asyncio.to_thread(self.own.ask, copy, self.out / "listen")
                wiring = resolve_parts(board_id, parts, own=self.own.now["buses"])
                self.put(dict(wiring, t="wiring", board=board_id))
                if wiring.get("open"):
                    raise Stop("\n".join(wiring["open"]))
                spec, notes = self.own.spec(copy, session_spec(board_id, wiring["bus"], firmware, wiring["gpio"], files={}, timing=self.timing), net or {})
                if spec["board"]["engine"] == "esp-emu":   # installed by the user
                    espemu.default_exe()
            except (Stop, ValueError, EngineError) as ex:
                self.put({**done, "ok": False, "seconds": round(time.monotonic() - t0, 1), **self.own.found(), "errors": build_errors(str(ex)) or str(ex).splitlines()[-12:]})
                return {"ok": False}   # told with the build
            self.put({**done, "ok": True, "seconds": round(time.monotonic() - t0, 1), "elf": str(p["elf"]), "notes": notes, **self.own.found()})
            path = self.out / "session.yaml"
            path.write_text(yaml.safe_dump(spec, sort_keys=False))
            self._begin(LiveSession(path, self.out / "run", watch=watch or BOARDS[board_id]["watch"]), inputs, p["root"])
            self.parts, self.board_id, self.env = parts, board_id, p.get("env")
            return {"ok": True}

    def _begin(self, sess: LiveSession, inputs: list | None, source_root) -> None:
        sess.listeners.append(self.put)
        if (self.out / "firmware" / "src").is_dir() and sess.run.board["engine"] != "esp-emu":   # which does not tell what runs
            sess.coverage_on(source_root)
        sess.on_keep = lambda key, m: self.put({"t": "keep", "key": key, "input": m})
        if inputs:
            sess.restore(inputs)
        self.sess, self.thread = sess, threading.Thread(target=sess.run_forever, daemon=True)
        self.thread.start()

    async def build_run(self, board_id: str, files: dict, parts: list | None, watch=None, inputs: list | None = None, exact: bool = False) -> dict:
        """inputs: what the project keeps (simora/keptinputs.py); they are there before the firmware runs. exact: the app's own files without the
        optimiser, so that every line that ran is known (simora/coverage.py)."""
        async with self.busy:
            await self.stop_session()
            if board_id not in BOARDS:
                return {"ok": False, "error": f"unknown board {board_id!r}; boards: {', '.join(BOARDS)}"}
            wiring = resolve_parts(board_id, DEFAULT_PARTS if parts is None else parts)
            self.put(dict(wiring, t="wiring", board=board_id))
            try:
                p = prepare(board_id, files, wiring)
            except (ValueError, EngineError) as e:
                return {"ok": False, "error": str(e)}
            files, net, ble, buses = p["files"], p["net"], p["ble"], p["buses"]
            write_project({k: v for k, v in files.items() if k != EXACT}, self.out / "project")   # ValueError for files it does not take
            if exact:
                (self.out / "project" / EXACT).touch()
            self.put({"t": "build", "state": "running", "board": board_id})
            r = await self._build(self.out / "project", p["env"], self.out / "firmware")
            if not r["ok"]:
                res = {"ok": False, "errors": r.get("errors") or [], "build_log_tail": r["log_tail"][-10:]}
                if any("is not a member of 'pins'" in e for e in res["errors"]):   # names come from the parts
                    res["pins_h_names"] = re.findall(r"constexpr\s+[\w:]+\s+(\w+)\s*=", files["include/pins.h"])
                    res["hint"] = ("pins.h names come from the part names: a part named eth gives ETH_CS, env gives "
                                   "ENV_ADDR. Use one of pins_h_names, or rename the part.")
                return res
            spec = session_file(board_id, wiring["bus"], self.out / "firmware" / "firmware.elf", self.out, wiring["gpio"],
                                network=net, ble=ble, serve=server_port(files), buses=buses, files=files, timing=self.timing)
            sess = LiveSession(spec, self.out / "run", watch=watch or BOARDS[board_id]["watch"])
            self.parts = parts
            self.board_id, self.env = board_id, p["env"]
            self._begin(sess, inputs, r["slot"])
            return {"ok": True, "build_seconds": r["seconds"], "size": r["size"]}

    async def _build(self, project: Path, env: str, out: Path, **about) -> dict:
        r = await asyncio.to_thread(self.pool.build, project, env, out, base=BASE, progress=lambda step, n, first: self.put(
            {"t": "build", "state": "progress", "step": step, "compiled": n, "first": first, **about}))
        self.put({"t": "build", "state": "done", **about, "ok": r["ok"], "seconds": r["seconds"], "size": r["size"],
                  "compiled": r["compiled"], "cached": r.get("cached", False), "log_tail": r["log_tail"][-12:], "errors": r.get("errors") or []})
        return r

    async def offer_update(self, files: dict, parts: list | None, path: str = "/fw.bin", interrupt: str = "none") -> dict:
        """Builds the app as it is now, while the session goes on, and lets the session's server offer it (simora/liveupdate.py)."""
        async with self.busy:
            if not self.sess or not self.thread.is_alive():
                return {"ok": False, "error": "no session running: build and run the first version, then change the code and offer it"}
            while not self.sess.run.vt and self.thread.is_alive():   # known once the engine runs
                await asyncio.sleep(0.05)
            if not self.sess.updates:
                self.sess.offer_update(b"")   # says why not
            p = prepare(self.board_id, files, resolve_parts(self.board_id, DEFAULT_PARTS if parts is None else parts))
            write_project(p["files"], self.out / "update" / "project")
            self.put({"t": "build", "state": "running", "board": self.board_id, "update": True})
            r = await self._build(self.out / "update" / "project", self.env, self.out / "update" / "firmware", update=True)   # the build of the app that runs
            if not r["ok"]:
                return {"ok": False, "errors": r.get("errors") or [], "build_log_tail": r["log_tail"][-10:]}
            version = self.sess.offer_update((self.out / "update" / "firmware" / "firmware.bin").read_bytes(), path, interrupt)
            return {"ok": True, "version": version, "build_seconds": r["seconds"]}

    START_LIMIT_S, STALL_LIMIT_S = 180.0, 20.0   # real seconds without progress; the first Renode on a computer compiles the models first

    async def wait_vt(self, seconds: float):
        """Waits until the session's firmware has run `seconds` more (or ended); returns its new UART lines."""
        if not self.sess:
            return []
        r = self.sess.run
        n0, deadline = len(r.uart), r.vt + seconds
        seen, moved = r.vt, time.monotonic()
        while r.vt < deadline and self.thread.is_alive():
            if r.vt != seen:
                seen, moved = r.vt, time.monotonic()
            elif time.monotonic() - moved > (self.START_LIMIT_S if r.vt == 0 else self.STALL_LIMIT_S):
                break   # not a slow computer: the time stands still (paused, or stuck)
            await asyncio.sleep(0.05)
        return [line for _, line in r.uart[n0:]]

    # --- the assistant's tools (agent.TOOLS) ---
    async def tool_board_info(self, board: str):
        b = BOARDS[board]
        return {"board": board, "label": b["label"], "i2c_bus": b["i2c"], "traced_pins": b["watch"],
                "pins": BOARD_PINS[board], "starter_app": (TEMPLATES / f"{b.get('template', board)}.cpp").read_text(),
                "industrial": {
                    "can": not no_can(board) and
                           "vr::Can on a vr::CanBus{N, tx, rx} in app.cpp: the user's page is the other node",
                    "modbus": "vr::modbus::Master over vr::Rs485{uart, pins::RS485_DE} on vr::Uart uart{pins::UART_RS485, 9600} "
                              "(pins.h has both when the app includes verino_modbus.h): "
                              "an energy meter answers as unit 1 (input 0 voltage 0.1 V, input 1 frequency 0.1 Hz, "
                              "holding 16 sample period ms, coil 0 alarm); the user changes its registers",
                    "modem":
                             "LTE modem (Quectel EG915N): vr::Uart uart{pins::UART_MODEM, 115200}; Quectel modem{uart}; "
                             "(#include <quectel.h>, driver_api quectel). SIM ready, registers about 2 s after power-up, "
                             "APN \"internet\"; its TCP and MQTT clients reach the session's HTTP stub and MQTT broker "
                             "(any host name, ports 80 and 1883; with TLS 443 and 8883, the server CA is the module file UFS:ca.pem). "
                             "modem_set changes the network (none: coverage lost)."}}

    async def tool_list_models(self):
        from .model import catalog as model_catalog, load

        def defaults(name):   # the value each input has until the user or set_input changes it
            try:
                return {k: v if isinstance(v, str) else round(v, 3) for k, v in load(name).current_inputs().items()}
            except Exception:   # noqa: BLE001 - a model that cannot start without its bus still lists
                return {}
        return [{**{k: m[k] for k in ("name", "bus", "inputs", "modelled", "not_modelled")},
                 **({"defaults": d} if (d := defaults(m["name"])) else {})} for m in model_catalog(proof=False)]

    async def tool_driver_api(self, name: str):
        from .agent import driver_header
        return driver_header(name)

    async def tool_list_modules(self):
        from .hwcatalog import modules
        return [{k: m[k] for k in ("id", "name", "model", "bus", "address", "address_options")} for m in modules()]

    async def tool_wire(self, board: str, parts: list):
        if board not in BOARDS:
            return f"error: unknown board {board!r}"
        w = resolve_parts(board, parts)
        return {"pins_h": w["pins_h"], "notes": w["notes"]}

    async def tool_part_input(self, part: str, value: float, input: str | None = None):
        if not self.sess:
            return "error: no session running"
        try:
            self.sess.part(part, value, input)
        except KeyError as ex:
            return f"error: {ex.args[0]}"
        return {"serial_next_1s": await self.wait_vt(1.0), **self.motor_states()}

    def output_states(self, span: float = 2.0) -> dict:
        """LEDs, relays and buzzers on the board's pins: on or off now, and how fast they changed in the last seconds."""
        from .gpioparts import from_pin, from_pwm
        run, out = getattr(self.sess, "run", None), {}
        for name, g in (getattr(self.sess, "gpio", None) or {}).items():
            if g["type"] not in ("led", "relay", "buzzer") or g.get("via"):
                continue
            level = getattr(run, "pin_level", {}).get(g["pin"])
            pwm = next((e for e in reversed(getattr(run, "pwm_events", [])) if e[0] == g["pin"]), None)
            if pwm:
                out[name] = from_pwm(g, pwm[1], pwm[2])
            elif level is not None:
                edges = []
                for p, _, at, prev in reversed(run.pin_events):
                    if at < run.vt - span:
                        break
                    if p == g["pin"] and prev is not None:
                        edges.append(at)
                out[name] = from_pin(g, level)
                if len(edges) > 2:   # whole periods between the first and the last edge
                    out[name]["blinks_hz"] = round((len(edges) - 1) / 2 / max(edges[0] - edges[-1], 1e-6), 2)
        return out

    def motor_states(self) -> dict:
        """The running motors and steppers as the page shows them, for the assistant's tool results."""
        ms = getattr(self.sess, "_motors", None) or {}
        cms = getattr(self.sess, "_chip_motors", None) or {}
        ss = getattr(self.sess, "_steppers", None) or {}
        ts = getattr(self.sess, "_tanks", None) or {}
        rs = getattr(self.sess, "_rooms", None) or {}
        segs = getattr(self.sess, "_seg_sent", None) or {}
        srs = getattr(self.sess, "_shiftregs", None) or {}
        tms = getattr(self.sess, "_tm1637", None) or {}
        sis = getattr(self.sess, "_shiftins", None) or {}
        kps = getattr(self.sess, "_keypads", None) or {}
        mxs = getattr(self.sess, "_muxes", None) or {}
        ams = getattr(self.sess, "_amuxes", None) or {}
        vias = getattr(self.sess, "_via_sent", None) or {}
        vt = getattr(getattr(self.sess, "run", None), "vt", 0)
        outs = self.output_states()
        return {**({"outputs": outs} if outs else {}),
                **({"motors": {n: cms[n].motor_state() if n in cms else m.state() for n, m in ms.items()}} if ms else {}),
                **({"steppers": {n: s.state(vt) for n, s in ss.items()}} if ss else {}),
                **({"tanks": {n: x.state() for n, x in ts.items()}} if ts else {}),
                **({"rooms": {n: x.state() for n, x in rs.items()}} if rs else {}),
                **({"displays": dict(segs)} if segs else {}),
                **({"shift_registers": {n: x.state() for n, x in srs.items()}} if srs else {}),
                **({"tm1637": {n: x.state() for n, x in tms.items()}} if tms else {}),
                **({"shift_inputs": {n: x.state() for n, x in sis.items()}} if sis else {}),
                **({"keypads": {n: x.state() for n, x in kps.items()}} if kps else {}),
                **({"mux_displays": {n: x.state() for n, x in mxs.items()}} if mxs else {}),
                **({"expander_parts": dict(vias)} if vias else {}),
                **({"analog_muxes": {n: x.state() for n, x in ams.items()}} if ams else {})}

    async def tool_build_and_run(self, board: str, app_cpp: str, parts: list, web: dict | None = None):
        files = {"src/app.cpp": app_cpp, **{k if k.startswith("web/") else "web/" + k.lstrip("/"): v
                                           for k, v in (web or {}).items()}}
        self.put({"t": "project", "board": board, "files": files, "parts": parts})
        res = await self.build_run(board, files, parts)
        if res.get("ok"):
            res["serial_first_3s"] = await self.wait_vt(3.0)
            if radio := self.lora_packets():
                res["radio"] = radio[-10:]
            res.update(self.motor_states())
            if self.sess and self.sess.error:
                res["session_error"] = self.sess.error
            if notes := getattr(getattr(self.sess, "run", None), "clock_notes", list)():
                res["clock_notes"] = notes
            if notes := getattr(getattr(self.sess, "run", None), "timing_notes", list)():
                res["too_early"] = notes   # works here, would not on the board
            if notes := getattr(getattr(self.sess, "run", None), "setup_notes", list)():
                res["chip_setup"] = notes   # why a bus is silent: a pin that something else took
            if (m := getattr(self.sess, "memory_now", None)) and (deep := [text for _, text in narrow(m.get("stacks"))]):
                res["stack_notes"] = deep
            faults = self.bus_faults()
            if faults:
                res["memory_faults"] = faults
                self.put({"t": "error", "error": faults["hint"]})   # the user sees what the assistant sees
        return res

    def _source_line(self, pc: str) -> str | None:
        """The function (and file:line when the build has debug info) of a program counter, via PlatformIO's
        arm-none-eabi-addr2line; None when it cannot tell."""
        import glob
        import subprocess
        elf = self.out / "firmware" / "firmware.elf"
        tools = sorted(glob.glob(str(Path.home() / ".platformio/packages/toolchain-gccarmnoneeabi*/bin/arm-none-eabi-addr2line")))
        if not elf.exists() or not tools:
            return None
        try:
            out = subprocess.run([tools[-1], "-f", "-C", "-e", str(elf), pc], capture_output=True, text=True,
                                 timeout=10).stdout.splitlines()
        except (OSError, subprocess.TimeoutExpired):
            return None
        func = out[0].strip() if out else ""
        where = out[1].strip() if len(out) > 1 else ""
        if func in ("", "??"):
            return None
        if func == "vr_app_main()":
            func = "VR_APP()"
        path, _, line = where.partition(":")
        line = line.split()[0] if line else "?"
        return f"in {func}" + (f" ({Path(path).name}:{line})" if path and line != "?" else "")

    def bus_faults(self) -> dict | None:
        """Accesses to unmapped memory so far in the running session, with a hint the assistant can act on."""
        eng = getattr(getattr(self.sess, "run", None), "engine", None)
        f = eng.bus_faults() if eng and hasattr(eng, "bus_faults") else None
        if f:
            where = self._source_line(f["first"]["pc"])
            if where:
                f["first"]["source"] = where
            f["hint"] = (f"the firmware accessed memory where the board has nothing {f['count']} times (first: "
                         f"{f['first']['access']} at {f['first']['address']}, pc {f['first']['pc']}"
                         f"{', ' + where if where else ''}): a bad pointer, "
                         "an index past the end of an array, or a buffer overrun. On the chip this is a bus fault "
                         "(HardFault) that stops the program.")
        return f

    async def tool_set_input(self, part: str, input: str, value):
        if not self.sess:
            return "error: no session running"
        mark = len(self.lora_packets())
        self.sess.set(part, input, value)
        return {"serial_next_2s": await self.wait_vt(2.0), **({"radio": sent} if (sent := self.lora_packets()[mark:]) else {})}

    async def tool_follow_signal(self, part: str, signal: dict, input: str | None = None):
        if not self.sess:
            return "error: no session running"
        try:
            self.sess.feed(part, signal, input)
        except (ValueError, KeyError, TypeError) as ex:
            return f"error: {ex}"
        return {"serial_next_2s": await self.wait_vt(2.0)}

    def lora_packets(self) -> list:
        """What the board's LoRa radio sent, and why the other end did not hear it."""
        air = self.sess.run.services.get("lora")
        return [p.get("text") or f"sent {p['data']!r}" + (f", lost: {p['lost']}" if p.get("lost") else "") for p in (air.packets if air else []) if p["dir"] != "tx"]

    async def tool_part_fault(self, part: str, mode: str):
        if not self.sess:
            return "error: no session running"
        self.sess.fault(part, mode)
        return {"serial_next_3s": await self.wait_vt(3.0)}

    async def tool_power_cycle(self):
        if not self.sess:
            return "error: no session running"
        self.sess.power()
        return {"serial_next_3s": await self.wait_vt(3.0)}

    async def tool_supply(self, volts: float):
        """The supply voltage from now on; the session refuses what the board's model does not cover."""
        if not self.sess:
            return "error: no session running"
        try:
            self.sess.supply(float(volts))
        except ValueError as e:
            return f"error: {e}"
        return {"serial_next_3s": await self.wait_vt(3.0)}

    async def tool_offer_update(self, app_cpp: str, path: str = "/fw.bin", interrupt: str = "none", wait_s: float = 40.0):
        """The update to app_cpp, and what became of it: until the new version is kept or the old one is back, at most wait_s."""
        if not self.sess:
            return "error: no session running"
        seen, sess = [], self.sess
        hear = lambda m: seen.append({k: v for k, v in m.items() if k != "t"}) if m.get("t") == "update" else None   # noqa: E731
        sess.listeners.append(hear)
        try:
            res = await self.offer_update({"src/app.cpp": app_cpp}, self.parts, path, interrupt)
            if not res["ok"]:
                return res
            serial, end = [], sess.run.vt + max(5.0, min(180.0, float(wait_s)))
            while sess.run.vt < end and self.thread.is_alive() and not any(u["state"] == "kept" or u.get("went_back") for u in seen):
                t = sess.run.vt
                serial += await self.wait_vt(1.0)
                if sess.run.vt == t:   # paused
                    break
            return dict(res, updates=seen, runs_now=sess._runs, serial_tail=serial[-25:])
        except (ValueError, KeyError) as ex:
            return f"error: {ex}"
        finally:
            sess.listeners.remove(hear)

    async def tool_battery(self, seconds: float = 10.0, mah: float | None = None):
        """The average current from now on, over `seconds` of the running session (simora/livebattery.py)."""
        if not self.sess:
            return "error: no session running"
        seconds = max(1.0, min(120.0, float(seconds)))
        sess, now = self.sess, self.sess.run.vt
        sess.battery()
        await self.wait_vt(seconds + 1.2)   # a message each second; the first slice starts the average
        m = sess.battery_now
        if m and "unknown" in m:
            return f"error: no estimate: {m['unknown']}"
        if not m or m["from_s"] < now:
            return f"error: {sess.error or 'no estimate: the session is paused or did not go on'}"
        out = {k: m[k] for k in ("average_ma", "shares", "not_known", "chip", "chip_mhz") if k in m}
        if gone := [u for u in m.get("not_known", ()) if u.startswith("chip ")]:
            return {**out, "note": f"the data sheet gives no current for {', '.join(gone)}: the average is only the rest"}
        return {**out, "seconds": round(m["vt"] - m["from_s"], 1), **({"days": float(f"{float(mah) / m['average_ma'] / 24:.4g}")} if mah and m["average_ma"] else {}),
                "note": "estimated from data sheets, not measured; no regulator or board leakage"}

    async def tool_memory(self):
        """How deep the stacks went and what the heap does (simora/livememory.py)."""
        if not self.sess:
            return "error: no session running"
        sess = self.sess
        if not sess.memory_now:
            await self.wait_vt(1.5)
        if not (m := sess.memory_now):
            return f"error: {sess.error or 'this board does not let its memory be read (ESP32-C5 and C6), or the session is paused'}"
        out = {k: m[k] for k in ("stacks", "heap") if k in m}
        if bad := [text for _, text in narrow(m.get("stacks"))]:
            out["warnings"] = bad
        return {**out, "note": "bytes; a stack's left is what was never used since power-up. The heap's lost_per_hour needs 20 s and more"}

    async def tool_coverage(self):
        """What of the app has not run yet (simora/livecoverage.py), with the lines' text."""
        if not self.sess:
            return "error: no session running"
        sess = self.sess
        if not sess.coverage_now:
            await self.wait_vt(1.5)
        if not (m := sess.coverage_now):
            return f"error: {sess.error or 'this board does not tell what runs (ESP32-C5 and C6), or the session is paused'}"
        sess.inputs.put(("coverage",))   # as it is now, not as it was up to a second ago
        await self.wait_vt(0.2)
        m, text = sess.coverage_now, {}
        for file in m.get("lines", {}):
            p = self.out / "project" / file
            text[file] = p.read_text().splitlines() if p.is_file() else []
        lines = []
        for span in spans_of(m, "never"):
            file, _, at = span.rpartition(":")
            n = int(at.split("-")[0])
            lines.append(f"{span}: {text[file][n - 1].strip()}" if file in text and n <= len(text[file]) else span)
        out = {"functions": m["functions"], "functions_never_ran": m["never"], "lines_never_ran": lines[:40]}
        if m["not_linked"]:
            out["called_from_nowhere"] = m["not_linked"]
        if "ended" in m:
            out["of"] = "the first version: an update over the air runs now"
        return {**out, "note": "since the first power-up of this session. The functions are exact"
                + ("" if m.get("lines_exact") else "; the lines are about right, the optimiser moved and merged code")}

    STRESS_LIMIT_S = 900.0   # real seconds: every power cut starts the engine again

    async def tool_try_failures(self, window_s: float = 4.0):
        """simora/stress.py in the running session: what the page's "Try failures" does."""
        if not self.sess:
            return "error: no session running"
        sess, end = self.sess, time.monotonic() + self.STRESS_LIMIT_S
        sess.stress_result = None
        sess.stress(window_s)
        while sess.stress_result is None and self.thread.is_alive() and time.monotonic() < end:
            await asyncio.sleep(0.1)
        res = sess.stress_result
        if res is None:
            return f"error: {sess.error or 'the check did not finish'}"
        return {k: res[k] for k in ("result", "error", "normal", "trials", "findings") if k in res}

    async def tool_press(self, pin: str = "", part: str = "", bounce_ms: float = 0):
        """Presses a button part by name (its active level, as the user's click does) or, for a pin with no
        part on it, drives the pin low for 0.3 s. A pin that belongs to a button part goes through the part: a
        bare drive would fight the part's own level, and the press was lost (found by a Sonnet eval agent)."""
        if not self.sess:
            return "error: no session running"
        key = part or pin
        gpio = getattr(self.sess, "gpio", {}) or {}
        btn = next((g["name"] for g in gpio.values() if g.get("type") == "button"
                    and key in (g.get("name"), g.get("pin"))), None)
        sw = next((g["name"] for g in gpio.values() if g.get("type") in ("joystick", "encoder")   # their switch
                   and key in (g.get("name"), (g.get("pins") or {}).get("sw"))), None)
        if btn or sw:
            b = f"bounce:{float(bounce_ms)}" if btn and bounce_ms else None   # a real switch's contact bounce
            self.sess.part(btn or sw, 1, b if btn else "press")
            held = await self.wait_vt(0.3)   # a falling-edge handler prints while the button is still held
            self.sess.part(btn or sw, 0, b if btn else "press")
        else:
            if part:
                return f"error: no button part named {part!r} (parts: {', '.join(gpio) or 'none'})"
            self.sess.drive(pin, 0)
            held = await self.wait_vt(0.3)
            self.sess.drive(pin, 1)
        return {"serial_next_1s": held + await self.wait_vt(1.0), **self.motor_states()}   # what the press changed

    async def device_http(self, path: str, method: str = "GET", body: str = "", port: int = 80) -> dict:
        """A browser's request to the server on the running device (gzip asked and undone); the firmware keeps
        running while it is answered. {"status", "body", "encoding"} or {"error"}."""
        import socket
        from .runner import _http_parts
        served = getattr(self.sess.run, "served", {}) or {}
        if port not in served:
            return {"error": f"the device serves no port {port} (the app starts no web server, or this board has no network)"}
        box = {}

        def go():
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and "raw" not in box:
                try:
                    with socket.create_connection(("127.0.0.1", served[port]), timeout=5) as s:
                        s.sendall(f"{method} {path} HTTP/1.0\r\nHost: device\r\nAccept-Encoding: gzip\r\n"
                                  f"Content-Length: {len(body.encode())}\r\n\r\n{body}".encode())
                        data = b""
                        while chunk := s.recv(4096):
                            data += chunk
                    if data:
                        box["raw"] = data
                except OSError:
                    time.sleep(0.3)
        th = threading.Thread(target=go, daemon=True)
        th.start()
        while th.is_alive():
            await self.wait_vt(0.1)
        if "raw" not in box:
            return {"error": f"no answer to {method} {path} on port {port}"}
        head, text, enc = _http_parts(box["raw"])
        return {"status": int(head.split(" ", 2)[1]) if head.startswith("HTTP/") else 0, "body": text[:4000],
                **({"encoding": enc} if enc else {})}

    async def tool_http(self, path: str, method: str = "GET", body: str = ""):
        if not self.sess:
            return "error: no session running"
        return await self.device_http(path, method.upper(), body)

    async def tool_mqtt_publish(self, topic: str, payload: str):
        if not self.sess:
            return "error: no session running"
        broker = self.sess.run.services.get("mqtt")
        if not broker:
            return "error: no MQTT broker in this session (the app starts no network)"
        mark = len(broker.messages)
        self.sess.mqtt(topic, str(payload))
        lines = await self.wait_vt(1.5)
        return {"serial_next_1.5s": lines, "device_published": [
            {"topic": m["topic"], "payload": str(m["payload"])[:200]} for m in broker.messages[mark:] if m["client"] != "user"][-20:]}

    async def tool_phone(self, action: str, data: str = ""):
        """The phone next to a device that uses vr::ble: connect, write (one write to the serial service), disconnect."""
        if not self.sess:
            return "error: no session running"
        ble = self.sess.run.services.get("ble")
        if not ble:
            return "error: no Bluetooth LE in this session (the app does not use vr::ble)"
        if action == "connect" and (ble.connected or not ble.advertising):
            return "error: " + ("the phone is connected already" if ble.connected else "the device is not advertising")
        if action == "write" and not ble.ready:
            return "error: the phone is not connected"
        mark = len(ble.events)
        self.sess.ble(action, data)
        lines = await self.wait_vt(2.0)
        return {"serial_next_2s": lines, "phone_saw": ble.events[mark:][-20:], "connected": ble.ready}

    async def tool_mqtt_messages(self, last: int = 20):
        if not self.sess:
            return "error: no session running"
        broker = self.sess.run.services.get("mqtt")
        if not broker:
            return "error: no MQTT broker in this session (the app starts no network)"
        return [{"at_s": round(m["at_s"], 2), "client": m["client"], "topic": m["topic"], "payload": str(m["payload"])[:200]}
                for m in broker.messages[-int(last):]]

    async def tool_modem_set(self, network: str = "", sim: str = "", csq: int | None = None, drop_flows: bool = False):
        """The mobile network around the LTE modem: home / roaming / denied / none (coverage lost), the SIM
        (ready / absent), the signal (AT+CSQ 0..31), drop_flows (the carrier's NAT forgets the open connections)."""
        if not self.sess:
            return "error: no session running"
        if "modem" not in self.sess.run.services:
            return "error: no LTE modem in this session (the app has no Quectel object)"
        kw = {k: v for k, v in (("network", network), ("sim", sim)) if v}
        if csq is not None:
            kw["csq"] = int(csq)
        if drop_flows:
            kw["drop_flows"] = True
        if not kw:
            return "error: give network, sim or csq"
        self.sess.modem(**kw)
        return {"serial_next_2s": await self.wait_vt(2.0)}

    async def tool_modbus_set(self, table: str, start: int, values: list):
        if not self.sess:
            return "error: no session running"
        mb = self.sess.run.services.get("modbus")
        if not mb:
            return "error: no Modbus bus in this session"
        self.sess.modbus(sorted(mb.devices)[0], table, int(start), values)
        return {"serial_next_2s": await self.wait_vt(2.0)}

    async def tool_modbus_read(self, table: str, start: int = 0, count: int = 8):
        if not self.sess:
            return "error: no session running"
        mb = self.sess.run.services.get("modbus")
        if not mb:
            return "error: no Modbus bus in this session"
        dev = mb.devices[sorted(mb.devices)[0]]
        return {str(a): dev.tables[table].get(a) for a in range(int(start), int(start) + int(count))}

    async def tool_read_serial(self, lines: int = 30):
        if not self.sess:
            return "error: no session running"
        return [line for _, line in self.sess.run.uart[-max(1, min(int(lines), 200)):]]
