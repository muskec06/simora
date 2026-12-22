# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Workbench server (S3-05, first slice): edit the app, build it, run it live, in one page.

    python -m simora app [--port 8765] [--max-sessions 4]

Serves the live board page with its code panel at http://127.0.0.1:<port>/ (127.0.0.1 only). On the page's
WebSocket the client sends {"t": "build_run", "board": "esp32c3", "files": {"src/app.cpp": "..."},
"parts": [...], "watch": [...]}: the server builds src/ and include/ in Simora's build base (simora/build.py,
fast rebuilds in fixed slots), then starts a live session of the firmware with those parts and streams it
(docs/live-protocol.md). A new build_run stops the running session first. Only the files under src/ and
include/ are taken; the parts are checked as a scenario's are before anything runs.
The source decides the services: vr::net (broker and HTTP stub), vr::ble (the phone), vr::Can (the page is
the other CAN node; ESP32 boards, Nucleo-F446RE/L476RG, Blue Pill), vr::modbus::Master (an energy meter on
the UART of its vr::UartBus{N, ...}).
An app that names pins::CAN, pins::UART_RS485 or pins::RS485_DE gets them in include/pins.h from Verino's can
and modbus examples for the board (DevKit and Nucleo boards; module boards write their own).
"""
import asyncio
import time
import json
import re
import threading
from pathlib import Path

import yaml

from .build import BASE, BuildPool
from .live import LiveSession
from .serve import WEB, Limits, _handle_client_message

TEMPLATES = Path(__file__).parent / "web" / "templates"
EXAMPLES = Path(__file__).parent / "web" / "examples"
# Example projects: code and parts that run on the listed boards (the pin solver wires them per board).
EXAMPLE_LIST = [
    {"id": "http_client", "label": "HTTP client (ESP)", "file": "http_client.cpp",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "web_server_wifi", "label": "Web server (ESP)", "file": "web_server_wifi.cpp",
     "parts": [{"name": "led", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "dashboard_esp", "label": "Live dashboard, WebSocket (ESP)", "file": "dashboard_esp.cpp", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "dashboard_w5500", "label": "Live dashboard, WebSocket (W5500)", "file": "dashboard_w5500.cpp", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_f767zi", "bluepill_f103c8"]},
    {"id": "web_server_w5500", "label": "Web server (W5500)", "file": "web_server_w5500.cpp",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_f767zi", "bluepill_f103c8", "esp32c3", "esp32"]},
    {"id": "ble_uart", "label": "BLE UART (ESP)", "file": "ble_uart.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "wifi_mqtt", "label": "Wi-Fi MQTT (ESP)", "file": "wifi_mqtt.cpp",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "w5500_mqtt", "label": "Ethernet MQTT (W5500)", "file": "w5500_mqtt.cpp",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "lamp", "type": "led"}],
     "boards": ["blackpill", "esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3",
                "nucleo_f411re", "nucleo_f446re", "nucleo_g071rb", "nucleo_l476rg", "nucleo_l432kc", "nucleo_f767zi", "bluepill_f103c8",
                "blackpill_f401cc"]},
    {"id": "can_node", "label": "CAN node", "file": "can_node.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "nucleo_f446re", "nucleo_l476rg", "bluepill_f103c8"]},
    {"id": "modbus_meter", "label": "Modbus RTU energy meter (RS-485)", "file": "modbus_meter.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "blackpill", "nucleo_l476rg", "nucleo_g071rb", "bluepill_f103c8"]},
]

# The boards of the first release (docs/history/phase-3.md): build env of simora/buildbase, simulated board, I2C bus
# name the parts use, and the pins the page traces and offers as buttons.
BOARDS = {
    "esp32c3": {"label": "ESP32-C3 DevKitM", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c3-devkitm-1", "i2c_pins": ("GPIO4", "GPIO5")},
    "esp32": {"label": "ESP32 DevKit", "env": "esp32", "board": {"engine": "qemu", "machine": "esp32"},
              "i2c": "i2c0", "watch": ["GPIO0", "GPIO18", "GPIO25"], "verino": "esp32dev", "i2c_pins": ("GPIO21", "GPIO22")},
    "esp32s3": {"label": "ESP32-S3 DevKitC-1", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                "i2c": "i2c0", "watch": ["GPIO0", "GPIO38"], "verino": "esp32-s3-devkitc-1", "i2c_pins": ("GPIO8", "GPIO9")},
    # bare modules on the user's own PCB: the same chip and firmware as the DevKit, only their pads wired
    "esp32c3-mini1": {"label": "ESP32-C3-MINI-1 module", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                      "i2c": "i2c0", "watch": [], "verino": "esp32-c3-mini-1", "i2c_pins": ("GPIO4", "GPIO5"),
                      "template": "module"},
    "esp32c3-wroom02": {"label": "ESP32-C3-WROOM-02 module", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                        "i2c": "i2c0", "watch": [], "verino": "esp32-c3-wroom-02", "i2c_pins": ("GPIO4", "GPIO5"),
                        "template": "module"},
    "esp32s3-wroom1": {"label": "ESP32-S3-WROOM-1 module (N8R8)", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                       "i2c": "i2c0", "watch": [], "verino": "esp32-s3-wroom-1-n8r8", "i2c_pins": ("GPIO8", "GPIO9"),
                       "template": "module"},
    "esp32s3-wroom1-n8": {"label": "ESP32-S3-WROOM-1 module (N8, no PSRAM)", "env": "esp32s3",
                          "board": {"engine": "qemu", "machine": "esp32s3"},
                          "i2c": "i2c0", "watch": [], "verino": "esp32-s3-wroom-1-n8", "i2c_pins": ("GPIO8", "GPIO9"),
                          "template": "module"},
    "xiao_esp32s3": {"label": "Seeed XIAO ESP32S3", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                     "i2c": "i2c0", "watch": [], "verino": "seeed_xiao_esp32s3", "i2c_pins": ("GPIO5", "GPIO6"),
                     "template": "module"},
    "nucleo_f411re": {"label": "Nucleo-F411RE", "env": "nucleo_f411re",
                      "board": {"engine": "renode", "platform": "stm32:STM32F411RE", "uart": "usart2", "systick_hz": 100_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f411re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_f446re": {"label": "Nucleo-F446RE", "env": "nucleo_f446re",
                      "board": {"engine": "renode", "platform": "stm32:STM32F446RE", "uart": "usart2", "systick_hz": 100_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f446re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_g071rb": {"label": "Nucleo-G071RB", "env": "nucleo_g071rb",
                      "board": {"engine": "renode", "platform": "stm32:STM32G071RB", "uart": "usart2", "systick_hz": 64_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_g071rb", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l476rg": {"label": "Nucleo-L476RG", "env": "nucleo_l476rg",
                      "board": {"engine": "renode", "platform": "stm32:STM32L476RG", "uart": "usart2", "systick_hz": 80_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l476rg", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l432kc": {"label": "Nucleo-L432KC (Nucleo-32)", "env": "nucleo_l432kc",
                      "board": {"engine": "renode", "platform": "stm32:STM32L432KC", "uart": "usart2", "systick_hz": 80_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l432kc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "nucleo_f767zi": {"label": "Nucleo-F767ZI (Nucleo-144)", "env": "nucleo_f767zi",
                      "board": {"engine": "renode", "platform": "simora:stm32f767.repl", "uart": "usart3",
                                "systick_hz": 216_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f767zi", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "bluepill_f103c8": {"label": "Blue Pill F103C8", "env": "bluepill_f103c8",
                        "board": {"engine": "renode", "platform": "stm32:STM32F103C8", "uart": "usart1", "systick_hz": 72_000_000},
                        "i2c": "i2c1", "watch": [], "verino": "bluepill_f103c8", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill_f401cc": {"label": "BlackPill F401CC", "env": "blackpill_f401cc",
                         "board": {"engine": "renode", "platform": "stm32:STM32F401CC", "uart": "usart1", "systick_hz": 84_000_000},
                         "i2c": "i2c1", "watch": [], "verino": "blackpill_f401cc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill": {"label": "BlackPill F411", "env": "blackpill",
                  "board": {"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1",
                            "systick_hz": 100_000_000},   # Verino runs the F411 at 100 MHz
                  "i2c": "i2c1", "watch": ["PA0", "PC13"], "verino": "blackpill_f411ce", "i2c_pins": ("PB7", "PB6")},
}
DEFAULT_PARTS = [{"name": "env", "model": "bme280", "address": 0x76, "set": {"temperature_c": 23.4, "humidity_pct": 48}},
                 {"name": "oled", "model": "ssd1306", "address": 0x3C}]
SAFE_PATH = re.compile(r"^(src|include|web)/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")


def catalog() -> dict:
    """What the page needs to start a project: boards, their templates, default parts."""
    from .model import catalog as model_catalog
    models = [{"name": m["name"], "bus": m["bus"], "inputs": m["inputs"]} for m in model_catalog()]
    from .hwcatalog import board_data, modules
    from . import expanders
    return {"t": "catalog", "models": models, "boards": [{"id": k, "label": b["label"], "watch": b["watch"],
                                        "template": (TEMPLATES / f"{b.get('template', k)}.cpp").read_text(),
                                        "hw": board_data(b["verino"])} for k, b in BOARDS.items()],
            "modules": modules(), "parts": DEFAULT_PARTS,
            "expanders": {"pins": expanders.PINS, "types": {"pca9685": list(expanders.PWM)}, "default_types": list(expanders.DIGITAL),
                          "int": list(expanders.INT_LINE)},   # simora/expanders.py: parts on their pins (on: "io.GPA0")
            "examples": [{"id": e["id"], "label": e["label"], "boards": e["boards"], "parts": e["parts"],
                          "app": (EXAMPLES / e["file"]).read_text(),
                          "web": {k: (EXAMPLES / v).read_text() for k, v in e.get("web", {}).items()}} for e in EXAMPLE_LIST]}


def write_project(files: dict, dest: Path):
    """The client's src/, include/ and web/ files into dest (anything else, or a path with "..", is refused).
    web/ files are gzip-compressed into include/web_assets.h here with Verino's tools/web_assets.py (the build's
    pre-script would do the same; doing it here keeps the header in the project, so an unchanged page does not
    rebuild the app)."""
    if not files or "src/app.cpp" not in files:
        raise ValueError("a project needs src/app.cpp")
    for rel, text in files.items():
        if not SAFE_PATH.match(rel) or ".." in rel.split("/"):
            raise ValueError(f"file {rel!r}: only src/..., include/... and web/... names are taken")
        if not isinstance(text, str) or len(text) > 512_000:
            raise ValueError(f"file {rel!r}: text up to 500 KB")
    if dest.exists():
        for p in sorted(dest.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    for rel, text in files.items():
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        (dest / rel).write_text(text)
    if any(rel.startswith("web/") for rel in files):
        web_assets(dest)


def web_assets(project: Path):
    import importlib.util
    import os
    tool = Path(os.environ.get("VERINO_DIR", "")) / "tools" / "web_assets.py"
    if not tool.is_file():
        raise ValueError("web/ files need VERINO_DIR with tools/web_assets.py")
    spec = importlib.util.spec_from_file_location("verino_web_assets", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        (project / "include").mkdir(exist_ok=True)
        (project / "include" / "web_assets.h").write_text(mod.header(project / "web"))
    except ValueError as ex:
        raise ValueError(f"web/: {ex}")


def pin_id(pin: str) -> int:
    """Verino's PinId: the GPIO number on ESP, port * 16 + pin on STM32 (PC13 = 45)."""
    if pin.startswith("GPIO"):
        return int(pin[4:])
    if re.fullmatch(r"P[A-K]\d{1,2}", pin):
        return (ord(pin[1]) - ord("A")) * 16 + int(pin[2:])
    raise ValueError(f"pin {pin!r}: GPIO<n> or P<port><n>")


def resolve_parts(board_id: str, parts: list) -> dict:
    """The page's or the assistant's parts -> bus parts, gpio parts with pins, notes and include/pins.h.
    A part is {name, model, address} (a chip), {name, module[, address]} (a breakout from the catalog) or
    {name, type[, pin]} (a simple part; Verino's pin solver picks a missing pin, ESP and STM32 boards).
    The board's own LEDs and buttons are added as gpio parts."""
    from . import expanders, gpioparts, hwcatalog
    from .hwcatalog import morpho_place
    b = BOARDS[board_id]
    mods = {m["id"]: m for m in hwcatalog.modules()}
    bus, gpio, names = [], [], set()
    for p in parts:
        name = p.get("name")
        if not name or not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in names:
            raise ValueError(f"part name {name!r}: lower case, unique")
        names.add(name)
        if p.get("type") and "set" in p:   # a chip model's starting inputs; a simple part's come in while it runs
            raise ValueError(f"part {name}: \"set\" is for chip models; give a {p['type']} its inputs while it runs "
                             f"(part_input: {{\"part\": \"{name}\", \"value\": ...}}, with \"input\" where it has several)")
        if p.get("type") in gpioparts.MULTI:   # one pin per role (motors.py, steppers.py, scenes.py, panel.py)
            q = {k: p[k] for k in ("name", "type", "params") if p.get(k) is not None}
            why = gpioparts.check(dict(q, pin="?"))
            if why:
                raise ValueError(why)
            driver, ins = gpioparts.roles(q)
            for role, kind in ins.items():
                pin = (p.get("pins") or {}).get(role)
                gpio.append({"name": f"{name}_{role}", "type": {"pwm": "_mpwm", "adc": "_madc", "in": "_min", "in_pull": "_mpin"}.get(kind, "_mout"),
                             "of": name, "kind": p["type"], "role": role, "driver": driver, "params": q.get("params"),
                             **({"pin": pin} if pin else {})})
        elif "type" in p and p.get("on"):   # a simple part on an I/O expander's pin (simora/expanders.py)
            gpio.append({k: p[k] for k in ("name", "type", "params") if p.get(k) is not None})
            gpio[-1]["via"] = dict(zip(("part", "pin"), expanders.parse(p["on"])))
            why = gpioparts.check(dict(gpio[-1], pin="?"))
            if why:
                raise ValueError(why)
        elif "type" in p:
            gpio.append({k: p[k] for k in ("name", "type", "pin", "params") if p.get(k) is not None})
            why = gpioparts.check(dict(gpio[-1], pin=gpio[-1].get("pin") or "?"))
            if why:
                raise ValueError(why)
        elif "module" in p:
            m = mods.get(p["module"])
            if not m:
                raise ValueError(f"part {name}: unknown module {p['module']!r}")
            addr = p.get("address", m["address"])
            if m["bus"] == "i2c" and addr != m["address"] and addr not in m["address_options"]:
                raise ValueError(f"part {name}: {m['name']} answers on {m['address']:#04x}"
                                 + "".join(f" or {a:#04x} ({how})" for a, how in m["address_options"].items()))
            q = {"name": name, "model": m["model"], "address": addr, "module": m["id"]}
            if p.get("set"):
                q["set"] = p["set"]
            if p.get("mux"):
                q["mux"] = p["mux"]
            bus.append(q)
        else:
            bus.append({k: v for k, v in p.items() if k != "int"})   # a copy: bus and chip select are written into it below
            if p.get("int"):   # an I/O expander's interrupt output on a board pin (the solver picks it unless given)
                if p.get("model") not in expanders.INT_LINE:
                    raise ValueError(f"part {name}: int is for {', '.join(expanders.INT_LINE)}")
                gpio.append({"name": f"{name}_int", "type": "_int", "of": name, "model": p["model"], "role": "int",
                             **({"pin": p["int"]} if isinstance(p["int"], str) else {})})
    wire_bus = {m["model"] for m in mods.values() if m["bus"] == "pin"}   # single-wire sensors (DHT22): a pin each
    mbus = hwcatalog.model_buses()
    for q in [q for q in bus if q["model"] in wire_bus]:
        bus.remove(q)
        extra = {"set": q["set"]} if q.get("set") else {}
        two = mbus[q["model"]]["pin"].get("pins")   # e.g. HC-SR04 [trig, echo]: one gpio entry per pin
        if two:
            for k in two:
                pin = (q.get("pins") or {}).get(k)
                gpio.append({"name": f"{q['name']}_{k}", "type": "_" + k if k in ("trig", "echo", "sck", "dout") else "_wire",
                             "model": q["model"], "of": q["name"], "role": k, **({"pin": pin} if pin else {}), **extra})
        else:
            gpio.append({"name": q["name"], "type": "_wire", "model": q["model"], **({"pin": q["pin"]} if q.get("pin") else {}),
                         **extra})
    spi_parts = [q for q in bus if next(iter(mbus.get(q["model"], {})), None) == "spi"]
    if spi_parts:   # one SPI bus for all of them, a chip select each (the solver picks what is not given)
        for role in ("clk", "mosi", "miso"):
            gpio.append({"name": f"spi_{role}", "type": f"_spi_{role}"})
        for q in spi_parts:
            gpio.append({"name": f"{q['name']}_cs", "type": "_cs", "of": q["name"], "model": q["model"], "role": "cs",
                         **({"pin": q["cs"]} if q.get("cs") else {})})
    for q in bus:   # behind a TCA9548A: "mux.2" or {part, channel}
        if isinstance(q.get("mux"), str):
            m = re.fullmatch(r"([a-z][a-z0-9_]*)\.([0-7])", q["mux"])
            if not m:
                raise ValueError(f"part {q['name']}: mux {q['mux']!r}: write <tca9548a part>.<channel 0..7>, e.g. mux.2")
            q["mux"] = {"part": m.group(1), "channel": int(m.group(2))}
    from .check import _muxes
    why = _muxes([dict(q, bus=q.get("bus") or "i2c") for q in bus if q.get("address") is not None])
    if why:
        raise ValueError("; ".join(re.sub(r"board\.parts\[(\d+)\]", lambda x: "part " + bus[int(x.group(1))]["name"], w)
                                   for w in why))
    on_pin = {}
    for g in [g for g in gpio if g.get("via")]:   # the expander must be a bus part of this board, each pin once
        v = g["via"]
        exp = next((q for q in bus if q["name"] == v["part"]), None)
        if exp is None:
            raise ValueError(f"part {g['name']}: no expander part {v['part']!r} (add it as a bus part)")
        why = expanders.check(exp.get("model"), v["pin"], g["type"])
        if why:
            raise ValueError(f"part {g['name']}: {why}")
        if (v["part"], v["pin"]) in on_pin:
            raise ValueError(f"part {g['name']}: {v['part']}.{v['pin']} is already {on_pin[(v['part'], v['pin'])]}")
        on_pin[(v["part"], v["pin"])] = g["name"]
        v["model"] = exp["model"]
        if v["model"] == "pcf8574" and g["type"] == "led" and "active" not in (g.get("params") or {}):
            g["params"] = {**(g.get("params") or {}), "active": "low"}   # it can only sink: lit at 0 (NXP 8.1)
    via = [g for g in gpio if g.get("via")]
    gpio = [g for g in gpio if not g.get("via")]
    for o in hwcatalog.onboard_parts(b["verino"]):
        if o["name"] not in names and all(g.get("pin") != o["pin"] for g in gpio):
            gpio.append(o)
    notes = []
    sda, scl = b["i2c_pins"]
    if any(not g.get("onboard") for g in gpio):   # the solver picks missing pins and checks given ones
        try:
            wired, notes = hwcatalog.wire(b["verino"], {"i2c_sda": ("i2c_sda", sda), "i2c_scl": ("i2c_scl", scl)},
                                          [g for g in gpio if not g.get("onboard")])
        except SystemExit as e:   # the solver's own message: no free pin, pin not capable, ...
            raise ValueError(str(e)) from None
        byname = {w["name"]: w for w in wired}
        gpio = [byname.get(g["name"], g) for g in gpio]
    used = {b["i2c_pins"][0]: "I2C SDA", b["i2c_pins"][1]: "I2C SCL"}
    for g in gpio:
        if g["pin"] in used:
            raise ValueError(f"part {g['name']}: {g['pin']} is already {used[g['pin']]}")
        used[g["pin"]] = g["name"]
    five_volt = {   # what the simulation cannot show (S3-04c): 5 V signals on a 3.3 V board, supplies, timing
        "hcsr04": "{n}: the HC-SR04 runs on 5 V and its ECHO is 5 V; put a divider (1 k / 2 k) or a level shifter on ECHO",
        "hx711": "{n}: the HX711 module runs from 3V3 (the chip takes 2.6 to 5.5 V); the load cell's four wires go to "
                 "E+, E-, A+ and A- (excitation and signal, see the cell's sheet); keep PD_SCK high under 50 us, so read "
                 "the 24 bits with interrupts off (60 us high powers the chip down)",
        "lcd1602": "{n}: an LCD backpack powered from 5 V may pull SDA/SCL up to 5 V; check its pull-ups or use a level shifter",
    }
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "fan4"):
        notes.append(f"{n}: a 4-pin fan runs from its own 12 V; PWM at 25 kHz; TACH is open collector (a 10 k pull-up to "
                     "3V3; the pin's own pull-up is weak), two pulses a turn; the pulses run on ESP32 boards (QEMU), on STM32 boards TACH stays high")
    for g in gpio:
        if g["type"] == "fan":
            notes.append(f"{g['name']}: a 4-pin fan takes the pin on its PWM line (25 kHz) and its own 12 V; a 2-pin "
                         "fan needs a logic-level MOSFET and a flyback diode")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "sevenseg"):
        notes.append(f"{n}: a resistor (about 330 ohm) in series with every segment; COM to GND for a common "
                     "cathode digit, to 3V3 for a common anode one")
    for n, prm in {g["of"]: g.get("params") or {} for g in gpio if g.get("kind") == "shift595"}.items():
        drives = "a 7-segment digit (QA..QG to a..g, QH to dp)" if prm.get("drives") == "sevenseg" else "8 LEDs (QA..QH)"
        notes.append(f"{n}: 74HC595 on 3V3 with 100 nF from VCC to GND; OE to GND, SRCLR to 3V3; its outputs drive "
                     f"{drives}, each through about 330 ohm")
    for n, prm in {g["of"]: g.get("params") or {} for g in gpio if g.get("kind") == "sevenseg4"}.items():
        notes.append(f"{n}: a 4-digit display, common {prm.get('common', 'cathode')}: a resistor (about 330 ohm) in "
                     "every segment line a..g and dp; a digit's common pin carries up to eight segments' current, more "
                     "than a pin should, so switch D1..D4 through transistors (then set digit_on to their level)")
    for n, k in dict.fromkeys((g["of"], g["kind"]) for g in gpio if g.get("kind") in ("amux16", "amux8")):
        chip = {"amux16": "CD74HC4067 (C0..C15, S0..S3)", "amux8": "74HC4051 (Y0..Y7, S0..S2)"}[k]
        notes.append(f"{n}: {chip} on 3V3 with 100 nF from VCC to GND; EN (E on the 4051) to GND enables it; "
                     "every channel voltage must stay between GND and VCC; SIG goes to the ADC pin; its on-"
                     "resistance adds to each source's, so wait a few microseconds after a select change before "
                     "reading (see the datasheet)")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "keypad"):
        notes.append(f"{n}: a membrane keypad has no supply: its rows go to the R pins and its columns to the C pins "
                     "(check the keypad's pinout, connector order differs between makers); read the columns with "
                     "the pins' pull-ups and drive one row low at a time")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "shift165"):
        notes.append(f"{n}: 74HC165 on 3V3 with 100 nF from VCC to GND; CLK INH and SER to GND; each input A..H "
                     "has a 10 k pull-up to 3V3 and its switch to GND (closed reads 0); QH is H after SH/LD goes "
                     "high, then G .. A on the CLK rising edges")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "tm1637"):
        notes.append(f"{n}: a TM1637 display module; VCC and GND from the board (check that the module is rated for "
                     "3.3 V, many are sold for 3.3 to 5 V), CLK and DIO need pull-ups (most modules carry them); the "
                     "firmware drives DIO open drain and lets it go for the ninth clock of every byte (the chip's ACK)")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "room"):
        notes.append(f"{n}: switch the heater through a relay or SSR and the fan through a logic-level MOSFET, not "
                     "from the pins; the room sets the reading of its temperature sensor part")
    for n in dict.fromkeys(g["of"] for g in gpio if g.get("kind") == "tank"):
        notes.append(f"{n}: switch the pump through a relay board or a logic-level MOSFET on PUMP, not from the pin; "
                     "the level transmitter's output must be scaled to 0..3.3 V for LEVEL")
    for n, drv in dict.fromkeys((g["of"], g["driver"]) for g in gpio if g["type"] in ("_mout", "_mpwm") and g.get("kind") in ("motor", "stepper")):
        supply = {"a4988": "VMOT", "uln2003": "+ (5 V for a 28BYJ-48)"}.get(drv, "VM")
        notes.append(f"{n}: the motor runs from the driver's {supply} supply, not from the board; join the grounds" + ("; on the A4988 tie RESET to SLEEP, MS1-MS3 and ENABLE to GND "
                                                     "(full steps, enabled)" if drv == "a4988" else ""))
    for n, mdl in dict.fromkeys([(q["name"], q.get("model")) for q in bus]
                                + [(g.get("of", g["name"]), g.get("model")) for g in gpio if g.get("model")]):
        if mdl in five_volt:
            notes.append(five_volt[mdl].format(n=n))
    lines = ["// Generated by Simora from the workbench parts (pins chosen by Verino's pin solver). Do not edit.",
             "#pragma once", "#include <verino.h>", "", "namespace pins {",
             f"constexpr vr::PinId I2C_SDA = {pin_id(b['i2c_pins'][0])};   // {b['i2c_pins'][0]}",
             f"constexpr vr::PinId I2C_SCL = {pin_id(b['i2c_pins'][1])};   // {b['i2c_pins'][1]}",
             f"constexpr uint8_t I2C_PORT = {int(b['i2c'][3:])};   // {b['i2c'].upper()}"]
    for g in gpio:
        lines.append(f"constexpr vr::PinId {g['name'].upper()} = {pin_id(g['pin'])};   // {'SPI ' + g['type'][5:].upper() if g['type'].startswith('_spi') else (g['model'] + ' ' + expanders.INT_LINE[g['model']].upper() if g['type'] == '_int' else g.get('model')) or (g['driver'].upper() + ' ' + g['role'].upper() if g.get('driver') and g['driver'] not in gpioparts.NO_DRIVER else g['driver'] + ' ' + g['role'] if g.get('driver') else g['type'])} on {g['pin']}"
                     + (", on the board" if g.get("onboard") else ""))
    for g in via:   # the expander pin's number, as the chip's registers count it
        v = g["via"]
        lines.append(f"constexpr uint8_t {g['name'].upper()} = {expanders.index(v['model'], v['pin'])};   // {g['type']} on "
                     f"{v['part']} {v['pin']} (an expander pin, not a board pin)")
    spi_port = next((g["port"] for g in gpio if g["type"] == "_spi_clk" and "port" in g), None)
    if spi_port is not None:
        lines.append(f"constexpr uint8_t SPI_PORT = {spi_port};   // the SPI peripheral the solver chose")
    for p in bus:
        if p.get("address") is not None:
            lines.append(f"constexpr uint8_t {p['name'].upper()}_ADDR = {p['address']:#04x};   // {p['model']}")
            if p.get("mux"):
                lines.append(f"constexpr uint8_t {p['name'].upper()}_CH = {p['mux']['channel']};   // on "
                             f"{p['mux']['part']}'s channel {p['mux']['channel']}: select it before talking to {p['name']}")
    lines += ["}  // namespace pins", ""]
    for g in [g for g in gpio if g["type"] in ("_mout", "_mpwm", "_madc", "_min", "_mpin")]:   # the session's part: all its pins
        m = next((x for x in gpio if x["type"] == g["kind"] and x["name"] == g["of"]), None)
        if m is None:
            m = {"name": g["of"], "type": g["kind"], "pin": g["pin"], "pins": {},
                 "params": dict(g.get("params") or {}, **({"driver": g["driver"]} if g["kind"] not in gpioparts.NO_DRIVER else {}))}
            gpio.append(m)
        m["pins"][g["role"]] = g["pin"]
    for g in gpio:   # a pin sensor runs as a bus part on its pin(s)
        if g["type"] == "_wire":
            bus.append({"name": g["name"], "model": g["model"], "bus": "pin", "pin": g["pin"],
                        **({"set": g["set"]} if g.get("set") else {})})
        elif g["type"] == "_int":   # the model drives the pin (simora/model.py lines)
            q = next(x for x in bus if x["name"] == g["of"])
            q["lines"] = {expanders.INT_LINE[q["model"]]: g["pin"]}
        elif g["type"] == "_cs":   # an SPI part: its bus and chip select
            q = next(x for x in bus if x["name"] == g["of"])
            q["bus"], q["cs"] = f"spi{spi_port}", g["pin"]
        elif g.get("of") and g["type"] not in ("_mout", "_mpwm", "_madc", "_min", "_mpin"):   # an HC-SR04 or HX711 pin (motors: above)
            q = next((x for x in bus if x["name"] == g["of"]), None)
            if q is None:
                q = {"name": g["of"], "model": g["model"], "bus": "pin", "pins": {}, **({"set": g["set"]} if g.get("set") else {})}
                bus.append(q)
            q["pins"][g["role"]] = g["pin"]
    hw = hwcatalog.board_data(b["verino"]) if b["board"]["engine"] == "renode" else None
    for line in lines:   # pins only on the ST morpho connectors: say where they are (the drawing shows the header)
        m = re.search(r"// .*\b(P[A-K]\d{1,2})\b", line)
        place = m and "on the board" not in line and morpho_place(hw, m.group(1))
        if place:
            notes.append(f"{m.group(1)} is on the ST morpho connector {place}")
    for g in via:
        if g["via"]["model"] == "pcf8574" and g["type"] == "led":
            notes.append(f"{g['name']}: a PCF8574 pin only sinks current (its high is a weak pull-up): wire the LED "
                         "from 3V3 through its resistor to the pin, lit when the pin is 0 (active low)")
        if g["via"]["model"] == "pca9685" and g["type"] in ("servo", "fan"):
            notes.append(f"{g['name']}: the PCA9685's V+ feeds the {g['type']} (its own supply), its channel only the signal")
    for q in bus:
        if q.get("model") == "tca9548a":
            notes.append(f"{q['name']}: TCA9548A: RESET to 3V3 through a pull-up (low resets it); every channel used "
                         "needs pull-ups on its SDn and SCn (check the breakout: some have them on the main side only); "
                         "parts on different channels may share an address, on the same channel they may not")
    for q in bus:
        if q.get("model") in ("mcp23017", "mcp23s17", "mcp23008") and not q.get("module"):
            notes.append(f"{q['name']}: tie the {q['model'].upper()}'s RESET to 3V3 (the datasheet says it must be "
                         "externally biased; many breakouts do it already)"
                         + ("; A0..A2 too, even while IOCON.HAEN is off (the address is then 000)"
                            if q["model"] == "mcp23s17" else ""))
    for g in gpio:
        if g["type"] == "_int" and g["model"] in ("pcf8574", "pca9555", "tca9555"):
            notes.append(f"{g['of']}: the {g['model'].upper()}'s INT is open drain: a 10 k pull-up to 3V3 (the pin's "
                         "own pull-up is weak); it goes low when an input changes and a read of the port releases it")
        elif g["type"] == "_int" and g["model"] == "mcp23008":
            notes.append(f"{g['of']}: INT goes active when an enabled input changes; read_port() or captured() clears it")
        elif g["type"] == "_int":
            notes.append(f"{g['of']}: INTA shows port A's interrupts; call interrupt_output(true, ...) (IOCON.MIRROR) "
                         "for port B's on the same pin; read_port() or captured() clears them")
    return {"bus": bus, "gpio": gpio + via, "notes": notes, "pins_h": "\n".join(lines),
            "wires": hwcatalog.wires(b["verino"], b["i2c_pins"], [q for q in bus if q.get("bus") != "pin"],
                                     [g for g in gpio + via if g["type"] not in gpioparts.MULTI])}


def wants_network(board_id: str, files: dict, parts: list) -> bool:
    """An app that uses vr::net on an ESP board without a W5500: QEMU's Ethernet stands in for Wi-Fi, so the
    build takes the <env>_net variant (sdkconfig.net) and the session gets QEMU's NAT and the broker."""
    from .check import ETHERNET_MODELS
    app = (files or {}).get("src/app.cpp", "")
    return (BOARDS[board_id]["board"]["engine"] == "qemu" and "vr::net::" in app
            and not any(p.get("model") in ETHERNET_MODELS for p in parts))


def wants_ble(board_id: str, files: dict) -> bool:
    """An app that uses vr::ble on an ESP board: the <env>_ble build (NimBLE over UART1 HCI) and the session's
    BLE controller model, which the page drives as the phone."""
    return BOARDS[board_id]["board"]["engine"] == "qemu" and "vr::ble::" in (files or {}).get("src/app.cpp", "")


# Boards whose CAN controller Simora has run a scenario on (Verino's can example): QEMU's TWAI on the ESP32,
# S3 and C3; Renode's STMCAN on these STM32 platforms. Others have no CAN controller (F411, F401, G071) or no
# checked one yet.
CAN_PLATFORMS = {"stm32:STM32F446RE", "stm32:STM32F103C8", "stm32:STM32L476RG"}

# The Modbus slave the workbench puts on the app's RS-485 UART: Verino's modbus example's energy meter
# (input 0 voltage in 0.1 V, input 1 frequency in 0.1 Hz, holding 16 sample period, coil 0 alarm relay).
WORKBENCH_METER = {"unit": 1, "input": {"start": 0, "values": [2301, 500]}, "holding": {"start": 16, "values": [0]},
                   "coils": {"start": 0, "values": [0]}}


# Workbench board -> the board folder of Verino's can and modbus examples, whose pins.h name the CAN and RS-485
# pins with their source. Module boards are not listed: their pinouts differ from the DevKit's.
BUS_PIN_BOARDS = {"esp32c3": "esp32c3", "esp32": "esp32dev", "esp32s3": "esp32s3", "nucleo_f446re": "nucleo_f446re",
                  "nucleo_l476rg": "nucleo_l476rg", "bluepill_f103c8": "bluepill_f103c8", "blackpill": "blackpill_f411ce",
                  "nucleo_g071rb": "nucleo_g071rb"}
BUS_PIN_NAMES = {"CAN": "can", "UART_RS485": "modbus", "RS485_DE": "modbus", "UART_MODEM": "buses"}
BUS_PIN_FROM = {"UART_MODEM": "UART_GPS"}   # the LTE modem takes the UART that the buses example gives its GPS


def bus_pins(board_id: str, files: dict, taken: dict) -> list:
    """pins.h lines for the bus pins the app names (pins::CAN, pins::UART_RS485, pins::RS485_DE), copied from
    Verino's example for this board. `taken` maps PinId -> part name; a clash or a board without data raises."""
    from .hwcatalog import verino_dir
    app = (files or {}).get("src/app.cpp", "")
    wanted = [n for n in BUS_PIN_NAMES if re.search(rf"\bpins::{n}\b", app)]
    if not wanted:
        return []
    root, folder = verino_dir(), BUS_PIN_BOARDS.get(board_id)
    out = []
    for name in wanted:
        src = root and folder and root / "examples" / BUS_PIN_NAMES[name] / "boards" / folder / "pins.h"
        m = src and src.is_file() and re.search(rf"^constexpr vr::\w+ {BUS_PIN_FROM.get(name, name)}\s*(?:=\s*([^;]+)|\{{([^}}]*)\}});.*$",
                                                 src.read_text(), re.M)
        if not m:
            raise ValueError(f"pins::{name}: the workbench has no {dict(can='CAN', buses='modem UART').get(BUS_PIN_NAMES[name], 'RS-485')} "
                             f"pins for {BOARDS[board_id]['label']}; write them in app.cpp (vr::CanBus / vr::UartBus{{N, tx, rx}})")
        nums = [m.group(1)] if m.group(1) else m.group(2).split(",")[1:]   # a PinId, or a bus's tx and rx
        for e in nums:
            if not re.fullmatch(r"[\d\s*+]+", e):
                raise ValueError(f"pins::{name}: cannot read {e!r} in {src}")
            pid = eval(e)   # digits, * and + only (checked above)
            if pid in taken:
                raise ValueError(f"pins::{name} needs pin {pid}, which {taken[pid]} uses; move that part")
            taken[pid] = f"pins::{name}"
        line = m.group(0).replace(f" {BUS_PIN_FROM[name]}", f" {name}", 1) if name in BUS_PIN_FROM else m.group(0)
        out.append(line + "   // from Verino's " + BUS_PIN_NAMES[name] + " example" +
                   (f" ({BUS_PIN_FROM[name]})" if name in BUS_PIN_FROM else ""))
    return out


def bus_taken(board_id: str, wiring: dict, files: dict) -> dict:
    """PinId -> user of the pins a bus pin must not take: the user's parts, and the I2C pins when an I2C part
    or the app uses I2C. The board's own LEDs and buttons are left out: Verino's examples share them, as a
    real board does."""
    taken = {pin_id(g["pin"]): g["name"] for g in wiring["gpio"] if not g.get("onboard") and g.get("pin")}
    if any(q.get("bus") is None or str(q["bus"]).startswith("i2c") for q in wiring["bus"]) \
            or re.search(r"\bpins::I2C_|\bvr::I2c\b", (files or {}).get("src/app.cpp", "")):
        taken.update({pin_id(p): "the I2C bus" for p in BOARDS[board_id]["i2c_pins"]})
    return taken


def wants_buses(board_id: str, files: dict) -> dict:
    """Industrial services the app's source asks for: `can` for a vr::Can, `modbus` (the workbench meter on the
    UART of its first vr::UartBus{N, ...}) for a vr::modbus::Master. Raises ValueError on a board without CAN."""
    import re
    app = (files or {}).get("src/app.cpp", "")
    b = BOARDS[board_id]["board"]
    out = {}
    if re.search(r"\bvr::Can\s+\w+", app):
        if b["engine"] != "qemu" and b.get("platform") not in CAN_PLATFORMS:
            raise ValueError(f"{BOARDS[board_id]['label']} has no CAN controller in Simora; CAN runs on the ESP32 "
                             "boards and the Nucleo-F446RE, Nucleo-L476RG and Blue Pill")
        out["can"] = {}
    if "vr::modbus::Master" in app:
        m = re.search(r"UartBus\s*\{\s*(\d+)", app) or re.search(r"UartBus UART_RS485\{\s*(\d+)", (files or {}).get("include/pins.h", ""))
        if not m:
            raise ValueError("vr::modbus::Master: give its vr::Uart a vr::UartBus{N, tx, rx} in app.cpp, so the "
                             "workbench knows where to put the meter")
        out["modbus"] = {"uart": int(m.group(1)), "devices": {"meter": dict(WORKBENCH_METER)}}
    if re.search(r"\bQuectel\s+\w+\s*[{(]", app):   # verino-drivers quectel: the workbench's LTE modem on its UART
        m = re.search(r"UART_MODEM\s*\{\s*(\d+)", (files or {}).get("include/pins.h", "")) or \
            (None if "pins::UART_MODEM" in app else re.search(r"UartBus\s*\{\s*(\d+)", app))
        if not m and "pins::UART_MODEM" in app:
            m = re.search(r"UART_GPS\{\s*(\d+)", (bus_pin_source(board_id) or ""))
        if not m:
            raise ValueError("Quectel modem: open its vr::Uart on pins::UART_MODEM (or a vr::UartBus{N, tx, rx}), so the "
                             "workbench knows where to put the modem")
        out["modem"] = dict(WORKBENCH_MODEM, uart=int(m.group(1)))
    return out


# The modem the workbench puts on the app's UART: an EG915N (S3-11), SIM ready, registered 2 s after power-up,
# APN "internet" (others are refused, as a real network would).
WORKBENCH_MODEM = {"family": "eg91xn", "apn": "internet", "register_s": 2,
                   "files": ["UFS:ca.pem"], "tls": {"ca": "UFS:ca.pem"}}   # TLS on 443/8883, verified by UFS:ca.pem


def bus_pin_source(board_id: str) -> str | None:
    from .hwcatalog import verino_dir
    root, folder = verino_dir(), BUS_PIN_BOARDS.get(board_id)
    f = root and folder and root / "examples" / "buses" / "boards" / folder / "pins.h"
    return f.read_text() if f and f.is_file() else None


def server_port(files: dict) -> int | None:
    """The port of the app's vr::net::TcpServer or vr::net::WebServer (its begin(N) call), or None: the session
    forwards it."""
    import re
    app = (files or {}).get("src/app.cpp", "")
    m = re.search(r"vr::net::(?:TcpServer|WebServer)\s+(\w+)", app)
    if not m:
        return None
    b = re.search(rf"\b{m.group(1)}\.begin\(\s*(\d+)", app)
    return int(b.group(1)) if b else 80


def session_file(board_id: str, parts: list, firmware: Path, dest: Path, gpio: list | None = None,
                 network: bool = False, ble: bool = False, serve: int | None = None, buses: dict | None = None) -> Path:
    b = BOARDS[board_id]
    board = dict(b["board"], name=f"workbench-{board_id}")
    if network:
        board["network"] = "user"
    board["parts"] = [{k: v for k, v in dict(p, bus=p.get("bus") or b["i2c"]).items() if k != "module"} for p in parts]
    if gpio:
        board["gpio_parts"] = [{k: g[k] for k in ("name", "type", "pin", "pins", "params", "via") if k in g} for g in gpio
                               if not g["type"].startswith("_")]
    spec = {"board": board, "firmware": str(firmware), "live": True}
    from .check import ETHERNET_MODELS
    if network or "modem" in (buses or {}) or any(p.get("model") in ETHERNET_MODELS for p in parts):   # broker, HTTP stub
        spec["services"] = {"mqtt": {}, "http": {"routes": []}}   # the page sets the stub's answers
    if ble:
        spec.setdefault("services", {})["ble"] = {}
    for name, svc in (buses or {}).items():   # can, modbus: the page plays the other nodes
        spec.setdefault("services", {})[name] = svc
    if serve and (network or any(p.get("model") in ETHERNET_MODELS for p in parts)):
        board["serve"] = [serve]
    path = dest / "session.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return path


class Bench:
    """One browser connection: its build, its live session, its assistant. The page's messages and the
    assistant's tools use the same methods, so the model can do only what the user can."""

    def __init__(self, out: Path, pool: BuildPool, put):
        # absolute: the session file names its firmware relative to itself, and a relative work folder (simora
        # eval's default --out eval-results) made it point into a folder that does not exist ("not built")
        self.out, self.pool, self.put = Path(out).resolve(), pool, put
        self.sess = self.thread = None
        self.busy = asyncio.Lock()

    async def stop_session(self):
        if self.sess:
            self.sess.stop()
            await asyncio.to_thread(self.thread.join, 30)
            self.sess = self.thread = None

    async def build_run(self, board_id: str, files: dict, parts: list | None, watch=None) -> dict:
        async with self.busy:
            await self.stop_session()
            if board_id not in BOARDS:
                return {"ok": False, "error": f"unknown board {board_id!r}; boards: {', '.join(BOARDS)}"}
            wiring = resolve_parts(board_id, DEFAULT_PARTS if parts is None else parts)
            self.put(dict(wiring, t="wiring", board=board_id))
            files = dict(files or {})
            net, ble = wants_network(board_id, files, wiring["bus"]), wants_ble(board_id, files)
            if net and ble:
                return {"ok": False, "error": "the workbench runs vr::net or vr::ble in one app, not both yet"}
            try:
                taken = bus_taken(board_id, wiring, files)
                extra = bus_pins(board_id, files, taken)
                files["include/pins.h"] = wiring["pins_h"].replace("}  // namespace pins", "\n".join(extra + ["}  // namespace pins"]), 1) \
                    if extra else wiring["pins_h"]
                buses = wants_buses(board_id, files)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            write_project(files, self.out / "project")   # ValueError for files it does not take
            self.put({"t": "build", "state": "running", "board": board_id})
            r = await asyncio.to_thread(self.pool.build, self.out / "project", BOARDS[board_id]["env"] + ("_net" if net else "_ble" if ble else ""),
                                        self.out / "firmware", base=BASE)
            self.put({"t": "build", "state": "done", "ok": r["ok"], "seconds": r["seconds"], "size": r["size"],
                      "compiled": r["compiled"], "log_tail": r["log_tail"][-12:], "errors": r.get("errors") or []})
            if not r["ok"]:
                res = {"ok": False, "errors": r.get("errors") or [], "build_log_tail": r["log_tail"][-10:]}
                if any("is not a member of 'pins'" in e for e in res["errors"]):   # names come from the parts
                    res["pins_h_names"] = re.findall(r"constexpr\s+[\w:]+\s+(\w+)\s*=", files["include/pins.h"])
                    res["hint"] = ("pins.h names come from the part names: a part named eth gives ETH_CS, env gives "
                                   "ENV_ADDR. Use one of pins_h_names, or rename the part.")
                return res
            spec = session_file(board_id, wiring["bus"], self.out / "firmware" / "firmware.elf", self.out, wiring["gpio"],
                                network=net, ble=ble, serve=server_port(files), buses=buses)
            sess = LiveSession(spec, self.out / "run", watch=watch or BOARDS[board_id]["watch"])
            sess.listeners.append(self.put)
            self.sess, self.thread = sess, threading.Thread(target=sess.run_forever, daemon=True)
            self.thread.start()
            return {"ok": True, "build_seconds": r["seconds"], "size": r["size"]}

    async def wait_vt(self, seconds: float):
        """Waits until the session's firmware has run `seconds` more (or ended); returns its new UART lines."""
        if not self.sess:
            return []
        r = self.sess.run
        n0, deadline = len(r.uart), r.vt + seconds
        for _ in range(int(seconds * 40) + 200):
            if r.vt >= deadline or not self.thread.is_alive():
                break
            await asyncio.sleep(0.05)
        return [line for _, line in r.uart[n0:]]

    # --- the assistant's tools (agent.TOOLS) ---
    async def tool_board_info(self, board: str):
        b = BOARDS[board]
        return {"board": board, "label": b["label"], "i2c_bus": b["i2c"], "traced_pins": b["watch"],
                "pins": BOARD_PINS[board], "starter_app": (TEMPLATES / f"{b.get('template', board)}.cpp").read_text(),
                "industrial": {
                    "can": (b["board"]["engine"] == "qemu" or b["board"].get("platform") in CAN_PLATFORMS) and
                           "vr::Can on a vr::CanBus{N, tx, rx} in app.cpp: the user's page is the other node",
                    "modbus": "vr::modbus::Master over vr::Rs485{uart, pins::RS485_DE} on vr::Uart uart{pins::UART_RS485, 9600} "
                              "(pins.h has both when the app includes verino_modbus.h): "
                              "an energy meter answers as unit 1 (input 0 voltage 0.1 V, input 1 frequency 0.1 Hz, "
                              "holding 16 sample period ms, coil 0 alarm); the user changes its registers",
                    "modem": BUS_PIN_BOARDS.get(board) and
                             "LTE modem (Quectel EG915N): vr::Uart uart{pins::UART_MODEM, 115200}; Quectel modem{uart}; "
                             "(#include <quectel.h>, driver_api quectel). SIM ready, registers about 2 s after power-up, "
                             "APN \"internet\"; its TCP and MQTT clients reach the session's HTTP stub and MQTT broker "
                             "(any host name, ports 80 and 1883; with TLS 443 and 8883, the server CA is the module file UFS:ca.pem). "
                             "modem_set changes the network (none: coverage lost)."}}

    async def tool_list_models(self):
        from .model import catalog as model_catalog, load

        def defaults(name):   # the value each input has until the user or set_input changes it
            try:
                return {k: round(v, 3) for k, v in load(name).current_inputs().items()}
            except Exception:   # noqa: BLE001 - a model that cannot start without its bus still lists
                return {}
        return [{**{k: m[k] for k in ("name", "bus", "inputs", "modelled", "not_modelled")},
                 **({"defaults": d} if (d := defaults(m["name"])) else {})} for m in model_catalog()]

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

    def motor_states(self) -> dict:
        """The running motors and steppers as the page shows them, for the assistant's tool results."""
        ms = getattr(self.sess, "_motors", None) or {}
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
        return {**({"motors": {n: m.state() for n, m in ms.items()}} if ms else {}),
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
            res.update(self.motor_states())
            if self.sess and self.sess.error:
                res["session_error"] = self.sess.error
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

    async def tool_set_input(self, part: str, input: str, value: float):
        if not self.sess:
            return "error: no session running"
        self.sess.set(part, input, value)
        return {"serial_next_2s": await self.wait_vt(2.0)}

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


# Pins the assistant may use per board (from the boards' pinouts; the page traces the watch pins).
BOARD_PINS = {
    "esp32c3": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "free_gpio": [0, 1, 2, 3, 6, 7, 8, 10], "boot_button": 9,
                "rgb_led_ws2812": 8, "avoid": "GPIO12-17 flash, GPIO18/19 USB, GPIO20/21 UART0"},
    "esp32": {"i2c": "I2C0 SDA GPIO21, SCL GPIO22", "free_gpio": [2, 4, 5, 13, 14, 15, 16, 17, 18, 19, 23, 25, 26, 27, 32, 33],
              "boot_button": 0, "dac": [25, 26], "adc1": [32, 33, 34, 35, 36, 39], "avoid": "GPIO6-11 flash, GPIO1/3 UART0"},
    "esp32s3": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "rgb_led_ws2812": 38, "boot_button": 0,
                "free_pins": "leave a part's pin out: wire() picks one",
                "avoid": "GPIO26-32 flash, GPIO33-37 octal PSRAM, GPIO43/44 UART0, GPIO19/20 USB"},
    "esp32c3-mini1": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "module": "bare module: no LED, no buttons; only its pads",
                      "free_pins": "leave a part's pin out: wire() picks one", "avoid": "GPIO20/21 UART0, strapping 2/8/9"},
    "esp32c3-wroom02": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "module": "bare module: no LED, no buttons; only its pads",
                        "free_pins": "leave a part's pin out: wire() picks one", "avoid": "GPIO20/21 UART0, strapping 2/8/9"},
    "esp32s3-wroom1": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "module": "bare module: no LED, no buttons; only its pads",
                       "free_pins": "leave a part's pin out: wire() picks one",
                       "avoid": "GPIO35-37 octal PSRAM, GPIO43/44 UART0, strapping 0/3/45/46"},
    "esp32s3-wroom1-n8": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "module": "bare module: no LED, no buttons; only its pads",
                          "free_pins": "leave a part's pin out: wire() picks one",
                          "avoid": "GPIO43/44 UART0, strapping 0/3/45/46 (IO35-37 are free: no octal PSRAM)"},
    "xiao_esp32s3": {"i2c": "I2C0 SDA GPIO5 (D4), SCL GPIO6 (D5)", "user_led": "USER_LED GPIO21, active low",
                     "free_pins": "leave a part's pin out: wire() picks one (only the D0..D12 pins)",
                     "avoid": "GPIO0 BOOT, GPIO19/20 USB; D6/D7 are UART0 (GPIO43/44)"},
    "nucleo_f411re": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_f446re": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_g071rb": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD4 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console (Arduino D0/D1 are PC5/PC4 here)"},
    "nucleo_l476rg": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_l432kc": {"i2c": "I2C1 SDA PB7 (Arduino D4), SCL PB6 (D5)", "user_led": "LD3 PB3 (D13), active high",
                      "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2 console TX (also A7); D4/D5 may be bridged to A4/A5 by SB16/SB18; D7/D8 share the 32 kHz crystal"},
    "nucleo_f767zi": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD1 PB0, LD2 PB7, LD3 PB14, active high",
                      "user_button": "B1 PC13", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PD8/PD9 ST-LINK console; PA7 (D11) and the other RMII pins go to the Ethernet PHY"},
    "bluepill_f103c8": {"i2c": "I2C1 SDA PB7, SCL PB6", "user_led": "PC13, active low",
                        "free_pins": "leave a part's pin out: wire() picks one",
                        "avoid": "PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal; F1 remaps pins per peripheral"},
    "blackpill_f401cc": {"i2c": "I2C1 SDA PB7, SCL PB6", "user_led": "PC13, active low",
                         "free_pins": "leave a part's pin out: wire() picks one",
                         "avoid": "PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal"},
    "blackpill": {"i2c": "I2C1 SDA PB7 (23), SCL PB6 (22)", "user_led": "PC13 (45), active low",
                  "key_button": "PA0 (0)", "free_pins": "leave a part's pin out: wire() picks one (PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal are taken)",
                  "note": "no WS2812 driver on STM32"},
}


async def _workbench(ws, root: Path, pool: BuildPool, limits: Limits, counter: list, model_factory=None):
    import websockets
    from .agent import Agent, default_model
    if limits.active >= limits.max_sessions:
        await ws.send(json.dumps({"t": "end", "reason": "busy", "error": "all sessions are in use; try again later"}))
        return
    limits.active += 1
    counter[0] += 1
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    put = lambda m: loop.call_soon_threadsafe(outbox.put_nowait, m)
    bench = Bench(root / f"bench-{counter[0]}", pool, put)
    agent = Agent(bench, (model_factory or default_model)(), put)

    async def pump():
        while True:
            m = await outbox.get()
            await ws.send(json.dumps(m, separators=(",", ":")))

    async def build_run(m):
        try:
            res = await bench.build_run(m.get("board"), m.get("files") or {}, m.get("parts"), m.get("watch"))
            if not res.get("ok") and res.get("error"):
                put({"t": "error", "error": res["error"]})
        except Exception as ex:   # files refused, parts that fail the scenario checks
            put({"t": "error", "error": str(ex)})

    sender = asyncio.create_task(pump())
    tasks = set()

    def spawn(coro):
        t = asyncio.create_task(coro)
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    try:
        from .agent import available_models, make_model
        put(dict(catalog(), assistant=agent.model is not None, assistant_models=available_models(),
                 assistant_model=getattr(agent.model, "id", None)))
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                put({"t": "error", "error": "bad message: not JSON"})
                continue
            if m.get("t") == "build_run":
                spawn(build_run(m))
            elif m.get("t") == "wire":
                try:
                    put(dict(resolve_parts(m.get("board"), m.get("parts") or []), t="wiring", board=m.get("board")))
                except (ValueError, KeyError) as ex:
                    put({"t": "error", "error": f"wiring: {ex}"})
            elif m.get("t") == "bom":   # parts and wiring list (S3-09b) for the page's Save buttons
                try:
                    from . import bom
                    b = bom.bill(m.get("board"), m.get("parts") or [])
                    put({"t": "bom", "board": m.get("board"), "markdown": bom.markdown(b), "bom_csv": bom.items_csv(b),
                         "wiring_csv": bom.wires_csv(b), "items": len(b["items"]), "wires": len(b["wires"])})
                except (ValueError, KeyError) as ex:
                    put({"t": "error", "error": f"parts list: {ex}"})
            elif m.get("t") == "model":   # the page's model picker: only ids with a key on this server
                chosen = make_model(str(m.get("id", "")))
                if chosen:
                    agent.model = chosen
                    put({"t": "model", "id": chosen.id})
                else:
                    put({"t": "error", "error": f"model {m.get('id')!r} is not available on this server"})
            elif m.get("t") == "evals_get":
                put(_evals_state(root))
            elif m.get("t") == "eval_run":
                spawn(_eval_run(m, root, pool, put))
            elif m.get("t") == "chat":
                put({"t": "chat", "role": "user", "text": str(m.get("text", ""))[:4000]})
                spawn(agent.ask(str(m.get("text", ""))[:4000]))
            elif bench.sess:
                _handle_client_message(bench.sess, raw)
            else:
                put({"t": "error", "error": "no session running: build_run first"})
    except websockets.ConnectionClosed:   # the browser went away
        pass
    except Exception as e:   # a server bug: logged and told to the page, not swallowed
        import traceback
        traceback.print_exc()
        try:
            await ws.send(json.dumps({"t": "end", "reason": "error", "error": f"server error: {type(e).__name__}: {e}"}))
        except Exception:
            pass
    finally:
        for t in list(tasks):
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await bench.stop_session()
        await asyncio.sleep(0.2)
        sender.cancel()
        limits.active -= 1


def _eval_root(root: Path) -> Path:
    import os
    return Path(os.environ.get("SIMORA_EVAL_DIR") or root.parent / "evals")


def _evals_state(root: Path) -> dict:
    """The page's Evaluations view: the newest results, the tasks, and the models this server can run."""
    from .agent import available_models
    from .evals import load_tasks
    runs = sorted(_eval_root(root).glob("*/results.json"), key=lambda p: p.stat().st_mtime)
    doc = json.loads(runs[-1].read_text()) if runs else None
    return {"t": "evals", "doc": doc, "runs": [p.parent.name for p in runs][-20:], "models": available_models(),
            "tasks": [{"id": x["id"], "title": x["title"], "board": x["board"]} for x in load_tasks()]}


EVAL_LOCK = asyncio.Lock()   # one evaluation at a time on a server: each run builds and simulates


async def _eval_run(m: dict, root: Path, pool, put):
    """Runs the chosen models on the chosen tasks (the user's keys are on this server; the page sends ids)."""
    from .agent import make_model
    from .evals import load_tasks, run_all
    if EVAL_LOCK.locked():
        put({"t": "eval_progress", "text": "an evaluation is already running on this server", "done": True})
        return
    async with EVAL_LOCK:
        models = [x for x in (make_model(str(i)) for i in (m.get("models") or [])) if x]
        tasks = load_tasks([str(i) for i in (m.get("tasks") or [])] or None)
        if not models or not tasks:
            put({"t": "eval_progress", "text": "choose at least one available model and one task", "done": True})
            return
        out = _eval_root(root) / time.strftime("%Y%m%d-%H%M%S")
        try:
            limit = m.get("max_cost")
            limit = min(float(limit), 50.0) if isinstance(limit, (int, float)) and limit > 0 else 3.0
            await run_all(models, tasks, out, pool, say=lambda s: put({"t": "eval_progress", "text": s}), max_cost=limit)
        except Exception as ex:
            put({"t": "eval_progress", "text": f"evaluation stopped: {ex}", "done": True})
        put(dict(_evals_state(root)))
        put({"t": "eval_progress", "text": f"results in {out}", "done": True})


def _page(connection, request):
    if request.headers.get("Upgrade", "").lower() == "websocket":
        return None
    from websockets.datastructures import Headers
    from websockets.http11 import Response
    if request.path.split("?")[0] not in ("/", "/index.html"):
        return Response(404, "Not Found", Headers([("Content-Length", "0")]), b"")
    body = WEB.read_text().replace("<body>", '<body data-served="1" data-bench="1">', 1).encode()
    return Response(200, "OK", Headers([("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
                                        ("Cache-Control", "no-store")]), body)


def run_app(port: int = 8765, limits: Limits | None = None, root: Path | None = None, slots: int = 2):
    import os
    import websockets
    from .engines import renode
    root = root or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "bench"
    root.mkdir(parents=True, exist_ok=True)
    pool, limits, counter = BuildPool(slots=slots), limits or Limits(), [0]
    if os.environ.get("SIMORA_POOL", "1") != "0":
        renode.POOL = renode.RenodePool(renode.default_exe(), size=1)

    async def main():
        async with websockets.serve(lambda ws: _workbench(ws, root, pool, limits, counter), "127.0.0.1", port,
                                    process_request=_page, max_size=4 * 1024 * 1024):
            print(f"Simora workbench: open http://127.0.0.1:{port}/", flush=True)
            await asyncio.Future()

    asyncio.run(main())
