# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Boards and breakout modules from Verino's chipdata (Simora plan S3-04b).

Verino owns the facts (chipdata/boards, chipdata/modules, each with its source); Simora only offers what
it can simulate: boards whose chip runs here, modules whose chip is a Simora model, at addresses the model
answers on. No-name breakouts are offered as "<chip> breakout" from the model alone, without invented labels.
Verino is found through VERINO_DIR (default: ../verino next to this repository).
"""
import copy
import functools
import os
from pathlib import Path

import yaml

from .model import MODELS


@functools.lru_cache(maxsize=512)
def _parsed(path: str, mtime_ns: int):
    return yaml.safe_load(Path(path).read_text())


def read_yaml(f: Path):
    """The file's content; parsed once per version of the file (one wiring asks for 150 of them), a copy for every caller."""
    return copy.deepcopy(_parsed(str(f), f.stat().st_mtime_ns))


def verino_dir() -> Path | None:
    d = Path(os.environ.get("VERINO_DIR") or Path(__file__).resolve().parents[2] / "verino")
    return d if (d / "chipdata").is_dir() else None


def model_buses() -> dict:
    out = {}
    for f in sorted(MODELS.glob("*.yaml")):
        spec = read_yaml(f)
        out[spec["name"]] = spec.get("bus", {})
    return out


# What Verino's board file does not have yet (its own entries win). Source: ESP32-C6-DevKitC-1 v1.2 user guide
# (Espressif), "Header Block" J1 and J3 from pin 1 (pin 16, not connected, left out) and "Description of Components".
BOARD_EXTRA = {"esp32-c6-devkitc-1": {
    "header": {"J1": ["3V3", "RST", 4, 5, 6, 7, 0, 1, 8, 10, 11, 2, 3, "5V", "GND"],
               "J3": ["GND", "TX:16", "RX:17", 15, 23, 22, 21, 20, 19, 18, 9, "GND", 13, 12, "GND"]},
    "onboard": [{"pin": 8, "part": "ws2812", "name": "RGB LED"},
                {"pin": 9, "part": "button", "active": "low", "name": "BOOT"}]},
    # Nuvoton's user manual of the board, Rev 1.00: table 2-1 and figures 4-2, 4-3 (the red LED from VDD to PB14; no user button)
    "numaker_m032se": {
    "header": {"LEFT": ["NC", "IOREF", "NRST", "3V3", "5V", "GND", "GND", "VIN", "A0:PB7", "A1:PB6", "A2:PB5", "A3:PB4", "A4:PB0", "A5:PB1"],
               "RIGHT": ["SCL:PC1", "SDA:PC0", "AREF", "GND", "D13:PA2", "D12:PA1", "D11:PA0", "D10:PA3", "D9:PA4", "D8:PA5",
                         "D7:PA6", "D6:PA7", "D5:PC2", "D4:PC3", "D3:PC5", "D2:PC4", "D1:PB3", "D0:PB2"]},
    "taken": {"PB12": "Nu-Link2-Me virtual COM port, UART0 RX", "PB13": "Nu-Link2-Me virtual COM port, UART0 TX", "PF0": "ICE_DAT to the Nu-Link2-Me",
              "PF1": "ICE_CLK to the Nu-Link2-Me", "PF2": "32 MHz crystal", "PF3": "32 MHz crystal", "PF4": "32.768 kHz crystal", "PF5": "32.768 kHz crystal"},
    "onboard": [{"pin": "PB14", "part": "led", "active": "low", "name": "LEDR1"}]}}


def board_data(verino_board: str) -> dict | None:
    root = verino_dir()
    f = root and root / "chipdata" / "boards" / f"{verino_board}.yaml"
    there = bool(f and f.exists())
    if not there and "taken" not in BOARD_EXTRA.get(verino_board, {}):   # what is whole here needs no file of Verino
        return None
    b = {**BOARD_EXTRA.get(verino_board, {}), **(read_yaml(f) if there else {})}
    return {"verino": verino_board, "header": b.get("header") or {}, "labels": b.get("labels") or {},
            "onboard": b.get("onboard") or [], "taken": {str(k): v for k, v in (b.get("taken") or {}).items()},
            "morpho": b.get("morpho") or {}}


def morpho_place(hw: dict, pin: str) -> str | None:
    """'CN7 pin 1' for a pin that is on the ST morpho connectors and not on the board's header, else None."""
    if not hw or any(str(e).split(":")[-1] == pin for row in hw.get("header", {}).values() for e in row):
        return None
    for conn, row in (hw.get("morpho") or {}).items():
        for i, e in enumerate(row):
            if str(e) == pin:
                return f"{conn} pin {i + 1}"
    return None


def modules() -> list:
    """Vendor modules that Simora can simulate, then one generic breakout per I2C/SPI model."""
    buses = model_buses()
    out, problems = [], []
    root = verino_dir()
    for f in sorted((root / "chipdata" / "modules").glob("*.yaml")) if root else []:
        m = read_yaml(f)
        why = module_problem(m, buses)
        if why:
            problems.append(f"{f.name}: {why}")
            continue
        out.append({"id": m["module"], "name": m["name"], "vendor": m["vendor"], "model": m["chip"], "bus": m["bus"],
                    "address": m.get("address"), "address_options": {int(k): v for k, v in
                                                                      (m.get("address_options") or {}).items()},
                    "pins": m["pins"], "signals": m.get("signals") or {}, "supply": m.get("supply")})
    for name, bus in buses.items():
        kind = next(iter(bus), None)
        addrs = (bus.get("i2c") or {}).get("addresses") or []
        out.append({"id": f"generic_{name}", "name": f"{name.upper().replace('_', ' ')} breakout", "vendor": None, "model": name,
                    "bus": kind, "address": addrs[0] if addrs else None,
                    "address_options": {a: "per the board" for a in addrs[1:]}, "pins": None, "signals": {},
                    "supply": None})
    modules.problems = problems
    return out


def module_problem(m: dict, buses: dict) -> str | None:
    if m.get("chip") not in buses:
        return f"chip '{m.get('chip')}' is not a Simora model"
    if m.get("bus") not in buses[m["chip"]]:
        return f"model {m['chip']} has no {m.get('bus')} bus"
    if m["bus"] == "i2c":
        allowed = set(buses[m["chip"]]["i2c"].get("addresses") or [])
        for a in [m.get("address"), *(m.get("address_options") or {})]:
            if int(a) not in allowed:
                return f"address {int(a):#04x} is not one model {m['chip']} answers on {sorted(allowed)}"
    return None


# --- auto-wiring: Verino's pin solver picks the pins (the tool decides) ---
ROLE = {"led": "output", "relay": "output", "buzzer": "pwm", "servo": "pwm", "fan": "pwm", "button": "input_pull",
        "pir": "input", "pot": "adc", "ldr": "adc", "ntc": "adc", "_wire": "output",   # _wire: a single-wire sensor's data pin
        "_trig": "output", "_echo": "input", "_sck": "output", "_dout": "input", "_mout": "output", "_mpwm": "pwm", "_madc": "adc", "_min": "input", "_mpin": "input_pull", "_int": "input_pull", "_line": "input",   # a motor driver's or a scene's pins; an expander's INT
        "_spi_clk": "spi_clk", "_spi_mosi": "spi_mosi", "_spi_miso": "spi_miso", "_cs": "spi_cs", "_dc": "output"}   # SPI parts


def _pins_module():
    import importlib.util
    import sys
    if "verino_pins" in sys.modules:
        return sys.modules["verino_pins"]
    root = verino_dir()
    if root is None:
        raise RuntimeError("auto-wiring needs Verino's tools/pins.py (VERINO_DIR)")
    spec = importlib.util.spec_from_file_location("verino_pins", root / "tools" / "pins.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["verino_pins"] = mod   # dataclasses look their module up there
    spec.loader.exec_module(mod)
    return mod


def gpio_num(pin) -> int | None:
    s = str(pin)
    return int(s[4:]) if s.startswith("GPIO") and s[4:].isdigit() else None


def wire(verino_board: str, locked: dict, parts: list) -> tuple[list, list]:
    """Pins for gpio parts that have none. locked: name -> (role, pin) already in use (the I2C pins);
    parts with a pin keep it (the solver checks it). Returns (parts with pins, notes). Verino's solver:
    ESP boards (esp-gpio-tool data), STM32 stand-alone boards (AF table) and nRF52 boards."""
    pins = _pins_module()
    board = pins.load_board(verino_board)    # SystemExit for a board the solver does not handle
    named = pins.is_named(board) if hasattr(pins, "is_named") else pins.is_stm32(board)   # an older Verino: no nRF52

    def given(pin):   # ESP: the GPIO number; STM32 and nRF52: the pin name (PB7, P0.26)
        return str(pin) if named else gpio_num(pin)

    devices = [{"name": n, "role": r, "gpio": given(g) if isinstance(g, str) else g} for n, (r, g) in locked.items()]
    for p in parts:
        d = {"name": p["name"], "role": ROLE[p["type"]]}
        if p["type"] in ("buzzer", "servo", "fan", "_mpwm"):
            d["hz"] = 25000 if p.get("kind") == "fan4" else {"servo": 50, "buzzer": 2000, "fan": 25000}.get(p["type"], 1000)
        if p.get("pin"):
            d["gpio"] = given(p["pin"])
        devices.append(d)
    res, plain = _solve_counting(pins, board, devices, parts)
    out = [dict(p, pin=pins.pin_name(board, res[p["name"]].gpio) if named else f"GPIO{res[p['name']].gpio}",
                **({"port": res[p["name"]].port} if res[p["name"]].port is not None else {}))
           for p in parts]
    notes = [f"{a.name}: {n}" for a in res.values() for n in a.notes]
    for n in plain:
        notes.append(f"{n}: no hardware counter reaches these pins here: vr::Counter and vr::Encoder will not start; count the edges with vr::Pin::on_falling")
    return out, notes


COUNTING = {("fan4", "tach"): "counter", ("encoder", "a"): "encoder_a", ("encoder", "b"): "encoder_b"}   # the solver's roles


def _solve_counting(pins, board, devices: list, parts: list) -> tuple[dict, list]:
    """The solver's answer, with a fan's tachometer and an encoder on pins that count in hardware as far as the chip has counters for
    them. Returns (name -> assignment, the parts that got plain inputs instead)."""
    counting = list(dict.fromkeys(p["of"] for p in parts if (p.get("kind"), p.get("role")) in COUNTING))
    of = {p["name"]: p for p in parts}
    for n in range(len(counting), -1, -1):
        tried = [dict(d, role=COUNTING[(p["kind"], p["role"])], bus=p["of"]) if (p := of.get(d["name"])) and p.get("of") in counting[:n]
                 and (p.get("kind"), p.get("role")) in COUNTING else d for d in devices]
        try:
            return {a.name: a for a in pins.solve(board, tried, wifi=False)}, counting[n:]
        except SystemExit:
            if not n:
                raise
    raise AssertionError


def onboard_parts(verino_board: str) -> list:
    """The board's own LEDs and buttons as gpio parts (a WS2812 is drawn from its data stream instead)."""
    b = board_data(verino_board) or {}
    out = []
    for d in b.get("onboard", []):
        if d["part"] in ("led", "button"):
            pin = d["pin"] if isinstance(d["pin"], str) else f"GPIO{d['pin']}"
            out.append({"name": d["name"].lower().replace(" ", "_"), "type": d["part"], "pin": pin,
                        "params": {"active": d["active"]}, "onboard": True})
    return out


# --- wires for the wiring view: which part pin goes to which board pin (the page only draws them) ---
# Pin labels of simple parts, in drawing order. Power: "3V3"/"5V"/"GND"; "SIG" is the part's GPIO.
SIMPLE_PINS = {
    "led": ("A", "K"), "buzzer": ("+", "-"), "button": ("1", "2"),
    "relay": ("VCC", "GND", "IN"),            # a relay board with a driver transistor
    "servo": ("GND", "V+", "SIG"),            # SG90 lead colours brown, red, orange
    "fan": ("GND", "PWM"),                    # a 4-pin fan's control line (or a MOSFET's gate); its + is the fan supply
    "pir": ("VCC", "OUT", "GND"),
    "pot": ("1", "W", "3"), "ldr": ("+", "OUT", "-"), "ntc": ("+", "OUT", "-"), "_wire": ("VCC", "DATA", "GND"), "_trig": ("VCC", "TRIG"), "_echo": ("ECHO", "GND"), "_sck": ("VCC", "SCK"), "_dout": ("DT", "GND"), "_int": ("INT",),   # ldr: the LDR and its fixed resistor as one divider
}
POWER_IN = {"VIN", "VCC", "V+", "VDD", "3V3"}


def _simple_nets(g: dict, supply: str) -> dict:
    """Part pin -> net ("SIG", "3V3", "5V", "GND") for a simple part, from its type and active level."""
    from .gpioparts import params
    t = g["type"]
    p = params(g) if not t.startswith("_") else {}
    low = p.get("active") == "low"
    if t == "led":
        return {"A": "3V3", "K": "SIG"} if low else {"A": "SIG", "K": "GND"}
    if t == "button":
        return {"1": "SIG", "2": "GND" if low else "3V3"}
    if t == "buzzer":
        return {"+": "SIG", "-": "GND"}
    if t == "relay":
        return {"VCC": supply, "GND": "GND", "IN": "SIG"}
    if t == "servo":
        return {"GND": "GND", "V+": supply, "SIG": "SIG"}   # SG90: 4.8-6 V supply (TowerPro datasheet)
    if t == "fan":
        return {"GND": "GND", "PWM": "SIG"}
    if t == "pir":
        return {"VCC": supply, "OUT": "SIG", "GND": "GND"}
    if t == "pot":
        return {"1": "3V3", "W": "SIG", "3": "GND"}
    if t == "_wire":
        return {"VCC": "3V3", "DATA": "SIG", "GND": "GND"}
    if t == "_trig":                       # HC-SR04: 5 V module (Elecfreaks datasheet)
        return {"VCC": supply, "TRIG": "SIG"}
    if t == "_echo":                       # a 5 V echo needs a divider on a 3.3 V MCU (the driver's note)
        return {"ECHO": "SIG", "GND": "GND"}
    if t == "_sck":                        # HX711 module from 3V3: its DOUT then has 3.3 V levels
        return {"VCC": "3V3", "SCK": "SIG"}
    if t == "_dout":
        return {"DT": "SIG", "GND": "GND"}
    if t == "_int":                        # an interrupt output (MCP23017: INTA)
        return {{"mcp23017": "INTA", "mcp23s17": "INTA", "xpt2046": "PENIRQ", "drv8830": "FAULTn"}.get(g.get("model"), "INT"): "SIG"}
    to = p.get("ldr_to", p.get("ntc_to"))   # ldr or ntc: the sensing element and its fixed resistor as one divider
    return {"+": "3V3" if to == "vref" else "GND", "OUT": "SIG", "-": "GND" if to == "vref" else "3V3"}


def wires(verino_board: str, i2c_pins: tuple, bus: list, gpio: list) -> list:
    """[{part, pin, board, net}]: one wire per connected part pin. `board` is a header entry the page knows:
    GPIO<n> / P<port><n>, or a power label from the board's header (3V3, 5V, GND)."""
    hw = board_data(verino_board) or {}
    labels = {str(e).split(":")[0] for row in hw.get("header", {}).values() for e in row}
    supply5 = "5V" if "5V" in labels else "3V3"
    mods = {m["id"]: m for m in modules()}
    out = []
    for p in bus:
        m = mods.get(p.get("module") or f"generic_{p['model']}")
        if not m or m["bus"] != "i2c":
            continue
        pins = m["pins"] or ["VCC", "GND", "SCL", "SDA"]
        sig = m["signals"] or {"SCL": "scl", "SDA": "sda"}
        jumper = (m["address_options"] or {}).get(p.get("address"), "")
        for label in pins:
            net = None
            mx = p.get("mux")   # behind a TCA9548A: its channel's SDn/SCn, not the board's pins
            if sig.get(label) == "sda":
                net, board = "SDA", f"{mx['part']} SD{mx['channel']}" if mx else i2c_pins[0]
            elif sig.get(label) == "scl":
                net, board = "SCL", f"{mx['part']} SC{mx['channel']}" if mx else i2c_pins[1]
            elif label.upper() in POWER_IN:
                net = board = "3V3"
            elif label.upper() == "GND":
                net = board = "GND"
            elif jumper.startswith(f"{label} to GND"):   # the address jumper, as the module's guide words it
                net = board = "GND"
            if net:
                out.append({"part": p["name"], "pin": label, "board": board, "net": net})
    spi = {g["type"][5:]: g["pin"] for g in gpio if g["type"].startswith("_spi_")}   # clk, mosi, miso
    for p in bus:   # an SPI part: the bus lines, its chip select and power (signal names, not a breakout's silkscreen)
        cs = next((g["pin"] for g in gpio if g["type"] == "_cs" and g.get("of") == p["name"]), None)
        m = mods.get(p.get("module") or f"generic_{p['model']}")
        if cs is None or not m or m["bus"] != "spi":
            continue
        lines = [("VCC", "3V3", "3V3"), ("GND", "GND", "GND"), ("SCK", spi.get("clk"), "SIG"), ("MOSI", spi.get("mosi"), "SIG")]
        if p["model"] not in ("st7789", "ili9341"):   # the displays here are written to only
            lines.append(("MISO", spi.get("miso"), "SIG"))
        lines.append(("CS", cs, "SIG"))
        dc = next((g["pin"] for g in gpio if g["type"] == "_dc" and g.get("of") == p["name"]), None)
        if dc:   # a colour display: its driver resets it by command, the backlight is always on
            lines += [("D/C", dc, "SIG"), ("RESET", "3V3", "3V3"), ("LED", "3V3", "3V3")]
        lines += [(g["role"].upper(), g["pin"], "SIG") for g in gpio if g["type"] == "_line" and g.get("of") == p["name"]]
        if p["model"] == "sx1262":
            lines.append(("NRESET", "3V3", "3V3"))
        if p["model"] == "mfrc522":   # NRSTPD low is the hard power-down (data sheet 8.6.1)
            lines.append(("RST", "3V3", "3V3"))
        out += [{"part": p["name"], "pin": label, "board": board, "net": net} for label, board, net in lines if board]
    for g in gpio:   # a motor driver board: its inputs, logic supply and ground (VM, the motor supply, is not
        if g["type"] not in ("_mout", "_mpwm", "_madc", "_min", "_mpin"):   # the board's: the page says so)
            continue
        out.append({"part": g["of"], "pin": g["role"].upper(), "board": g["pin"], "net": "SIG"})
        if g.get("kind") in ("joystick", "encoder") and g["role"] == "sw":   # module power and ground once
            out += [{"part": g["of"], "pin": "VCC" if g["kind"] == "joystick" else "+", "board": "3V3", "net": "3V3"},
                    {"part": g["of"], "pin": "GND", "board": "GND", "net": "GND"}]
        if g.get("kind") == "sevenseg" and g["role"] == "a":
            from .panel import params as panel_params
            anode = panel_params("sevenseg", g.get("params"))["common"] == "anode"
            out.append({"part": g["of"], "pin": "COM", "board": "3V3" if anode else "GND", "net": "3V3" if anode else "GND"})
        if g.get("kind") == "fan4" and g["role"] == "tach":   # the fan's 12 V is its own supply
            out.append({"part": g["of"], "pin": "GND", "board": "GND", "net": "GND"})
        if g.get("kind") == "shift595" and g["role"] == "ser":   # 74HC595: supply, OE on, SRCLR off (SN74HC595)
            out += [{"part": g["of"], "pin": pin, "board": net, "net": net}
                    for pin, net in (("VCC", "3V3"), ("GND", "GND"), ("OE", "GND"), ("SRCLR", "3V3"))]
        if g.get("kind") == "shift165" and g["role"] == "sh_ld":   # 74HC165: supply, CLK INH on, SER low
            out += [{"part": g["of"], "pin": pin, "board": net, "net": net}
                    for pin, net in (("VCC", "3V3"), ("GND", "GND"), ("CLK_INH", "GND"), ("SER", "GND"))]
        if g.get("kind") in ("amux16", "amux8") and g["role"] == "s0":   # supply, EN low (enabled)
            out += [{"part": g["of"], "pin": pin, "board": net, "net": net}
                    for pin, net in (("VCC", "3V3"), ("GND", "GND"), ("EN", "GND"))]
        if g.get("kind") == "tm1637" and g["role"] == "clk":   # the module's supply
            out += [{"part": g["of"], "pin": pin, "board": net, "net": net} for pin, net in (("VCC", "3V3"), ("GND", "GND"))]
        if g.get("kind") in ("joystick", "encoder", "sevenseg", "fan4", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8"):
            continue
        if g.get("kind") in ("tank", "room"):   # relays, MOSFETs, a transmitter: ground shared
            if g["role"] in ("level", "fan"):
                out.append({"part": g["of"], "pin": "GND", "board": "GND", "net": "GND"})
            continue
        if g["role"] in ("in1", "step"):   # the first input: the logic supply once per driver
            if g["driver"] != "uln2003":   # a ULN2003 board's + is the motor supply, not logic
                out.append({"part": g["of"], "pin": "VDD" if g["driver"] == "a4988" else "VCC", "board": "3V3",
                            "net": "3V3"})
            out.append({"part": g["of"], "pin": "GND", "board": "GND", "net": "GND"})
            if g["driver"] == "tb6612":   # STBY high: the bridge is on (TB6612FNG datasheet)
                out.append({"part": g["of"], "pin": "STBY", "board": "3V3", "net": "3V3"})
    for g in gpio:
        if g.get("onboard") or g["type"].startswith(("_spi", "_cs", "_dc", "_line", "_m")):
            continue
        for label, net in _simple_nets(g, supply5).items():
            board = f"{g['via']['part']} {g['via']['pin']}" if g.get("via") else g["pin"]   # an expander's pin
            out.append({"part": g.get("of", g["name"]), "pin": label, "board": board if net == "SIG" else net,
                        "net": "SIG" if net == "SIG" else net})
    return out
