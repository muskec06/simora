# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Parts and wiring list (plan S3-09b): what to buy and how to wire a workbench board on the bench.

From the same parts the workbench simulates (`app.resolve_parts`): the board, each part (a vendor module, a
generic breakout, a simple part with its driver board), the small parts the real circuit needs and the
simulation does not draw (series resistors, pull-ups, dividers, bulk capacitors, supplies), and one row per
wire (part pin -> board pin, net, what sits in the line). Output: CSV for a parts order, CSV for the wires,
and Markdown for a person at the bench.

The extra parts are rules, each with its reason; values come from the part's own parameters where it has
them (an NTC's r_fixed), otherwise from the source named in the row (datasheets, the Intel fan
specification, the Pololu A4988 page) or from Ohm's law with the numbers shown. They are a starting point
for the bench, not a design review.

    python -m simora bom <board> <parts.json | @file> [--out DIR]
"""
import csv
import io

LED_R = 330   # ohm: (3.3 V - 2.0 V red LED forward voltage) / 330 ohm = about 4 mA; check your LED's datasheet


def ohms(r: float) -> str:
    """4700 -> "4.7 k", 330 -> "330 ohm", 1e6 -> "1 M"."""
    r = float(r)
    return f"{r / 1e6:g} M" if r >= 1e6 else f"{r / 1e3:g} k" if r >= 1e3 else f"{r:g} ohm"


def _items_for(g: dict) -> list:
    """(description, qty, note) for one simple part, its driver board and what the bench circuit adds."""
    t, p = g["type"], g.get("params") or {}
    if t == "led":
        return [("LED", 1, ""), (f"resistor {LED_R} ohm", 1, f"in series with the LED: (3.3 V - 2.0 V) / {LED_R} ohm "
                                 "= about 4 mA for a red LED; choose for your LED's forward voltage")]
    if t == "button":
        return [("push button", 1, "no resistor: the firmware turns on the pin's pull-up" if p.get("active", "low") == "low"
                 else "active high: add a 10 k pull-down to GND")]
    if t == "buzzer":
        return [("buzzer (active, 3.3 V)", 1, "a passive buzzer needs a PWM tone; above about 20 mA drive it through a transistor")]
    if t == "relay":
        return [("relay module with driver transistor and flyback diode", 1,
                 f"active {p.get('active', 'high')}; never a bare relay coil on a pin")]
    if t == "servo":
        return [("SG90 micro servo", 1, "V+ 4.8-6 V (TowerPro SG90 datasheet); join the grounds")]
    if t == "fan":
        return [("fan: 4-pin PC fan, or 2-pin fan with logic-level MOSFET and flyback diode", 1, "the fan's own supply")]
    if t == "pir":
        return [("PIR motion module (HC-SR501 type)", 1, "")]
    if t == "pot":
        return [("potentiometer 10 k (linear)", 1, "")]
    if t == "ldr":
        return [("LDR (photoresistor)", 1, ""),
                (f"resistor {ohms(p.get('r_fixed', 10000))}", 1, "the divider's fixed resistor (part parameter r_fixed)")]
    if t == "ntc":
        return [(f"NTC thermistor {ohms(p.get('r25', 10000))}, beta {p.get('beta', 3950):g}", 1, ""),
                (f"resistor {ohms(p.get('r_fixed', 10000))}", 1, "the divider's fixed resistor (part parameter r_fixed)")]
    return []


def _multi_items(kind: str, driver: str | None, params: dict) -> list:
    if kind == "motor":
        name = {"tb6612": "TB6612FNG", "l298n": "L298N", "drv8833": "DRV8833"}.get(driver or "tb6612", driver)
        return [(f"{name} motor driver module", 1, ""), ("DC motor", 1, "rated for the driver's VM supply"),
                ("motor supply for VM", 1, "TB6612FNG: VM up to 13.5 V recommended, 1.2 A average per channel (Toshiba datasheet)"
                 if name == "TB6612FNG" else "within the driver's VM range"),
                ("capacitor 100 uF, rated above VM", 1, "across VM and GND, close to the driver")]
    if kind == "stepper" and driver == "uln2003":
        return [("ULN2003 driver board", 1, ""), ("28BYJ-48 stepper motor, 5 V", 1, ""),
                ("5 V supply (USB is enough)", 1, "a few hundred mA; not from the 3.3 V pin")]
    if kind == "stepper":
        return [("A4988 stepper driver carrier", 1, "set the current limit before connecting the motor (Pololu A4988 page)"),
                ("bipolar stepper motor, 200 steps", 1, ""),
                ("motor supply 8-35 V for VMOT", 1, "Pololu A4988 page"),
                ("capacitor 100 uF, rated above VMOT", 1, "across VMOT and GND (Pololu A4988 page)")]
    if kind == "fan4":
        return [("4-pin PC fan, 12 V", 1, ""), ("12 V supply for the fan", 1, ""),
                ("resistor 10 k", 1, "TACH pull-up to 3V3; the tachometer is open collector (Intel 4-wire fan specification)"),
                ("resistor 1 k", 1, "in series with PWM: limits what the fan's own pull-up feeds into the pin")]
    if kind == "joystick":
        return [("analog joystick module (KY-023 type)", 1, "power it from 3V3: its outputs go to ADC pins")]
    if kind == "encoder":
        return [("rotary encoder with push button (EC11, or a KY-040 module)", 1, "a KY-040's + to 3V3")]
    if kind == "sevenseg":
        common = (params or {}).get("common", "cathode")
        return [(f"7-segment digit, common {common}", 1, ""),
                ("resistor 330 ohm", 8, "one per segment and the decimal point")]
    if kind == "shift595":
        drives = (params or {}).get("drives", "leds")
        out = [("74HC595 shift register (DIP-16)", 1, "TI SN74HC595; runs from 2 V to 6 V, here from 3V3"),
               ("capacitor 100 nF", 1, "from the 74HC595's VCC to GND, close to the chip")]
        if drives == "sevenseg":
            out.append((f"7-segment digit, common {(params or {}).get('common', 'cathode')}", 1, "QA..QG to a..g, QH to dp"))
        else:
            out.append(("LED", 8, "one on each output QA..QH"))
        return out + [("resistor 330 ohm", 8, "one per output, in series with its LED or segment")]
    if kind == "sevenseg4":
        from .muxdisplay import params as mux_params
        q = mux_params(params)
        out = [(f"4-digit 7-segment display, common {q['common']}", 1, "segments a..g and dp shared, one common pin per digit"),
               ("resistor 330 ohm", 8, "one per segment line a..g and dp")]
        straight = q["digit_on"] == ("low" if q["common"] == "cathode" else "high")
        if not straight:   # digit_on set for transistor drive: NPN for common cathode (on high), PNP for anode (on low)
            out.append(("NPN transistor (e.g. 2N3904) with 1 k base resistor" if q["common"] == "cathode"
                        else "PNP transistor (e.g. 2N3906) with 1 k base resistor", 4, "one per digit's common pin"))
        return out
    if kind == "keypad":
        layout = (params or {}).get("layout", "4x4")
        return [(f"membrane keypad {layout}", 1, "rows and columns straight to the pins; the pins' pull-ups on the columns")]
    if kind in ("amux16", "amux8"):
        chip = "CD74HC4067 16-channel analog multiplexer breakout" if kind == "amux16" else "74HC4051 8-channel analog multiplexer (DIP-16)"
        return [(chip, 1, "on 3V3; EN to GND"), ("capacitor 100 nF", 1, "from VCC to GND, close to the chip")]
    if kind == "shift165":
        return [("74HC165 shift register (DIP-16)", 1, "TI SN74HC165; runs from 2 V to 6 V, here from 3V3"),
                ("capacitor 100 nF", 1, "from the 74HC165's VCC to GND, close to the chip"),
                ("push button or switch", 8, "one per input A..H, to GND"),
                ("resistor 10 k", 8, "pull-up to 3V3 on each input A..H")]
    if kind == "tm1637":
        n = (params or {}).get("digits", 4)
        return [(f"TM1637 {n}-digit LED display module", 1, "CLK and DIO with pull-ups on the module; check its "
                 "rating for 3.3 V")]
    if kind in ("tank", "room"):
        return [(f"{kind}: a simulated scene, nothing to buy", 0, "see the notes for the relay or MOSFET its outputs need")]
    return []


PIN_MODELS = {   # single-wire sensors (bus "pin"): the part and the resistor its line needs
    "dht22": [("DHT22 (AM2302) sensor", 1, ""), ("resistor 10 k", 1, "DATA pull-up to 3V3, unless the module has one (DHT22 datasheet)")],
    "dht11": [("DHT11 sensor", 1, ""), ("resistor 10 k", 1, "DATA pull-up to 3V3, unless the module has one (DHT11 datasheet)")],
    "ds18b20": [("DS18B20 temperature sensor", 1, ""), ("resistor 4.7 k", 1, "DQ pull-up to 3V3 (Maxim DS18B20 datasheet)")],
    "hcsr04": [("HC-SR04 ultrasonic module (5 V)", 1, ""),
               ("resistor 1 k", 1, "ECHO divider top: the 5 V echo to 3.3 V"), ("resistor 2 k", 1, "ECHO divider bottom")],
    "hx711": [("HX711 load-cell amplifier module", 1, "Avia HX711; RATE to GND: 10 samples/s, to VCC: 80 (check the module)"),
              ("load cell (4-wire, bar type, e.g. 5 kg, 1.0 mV/V)", 1, "E+ E- A+ A- on the module")],
}


def bill(board_id: str, parts: list, own: dict | None = None) -> dict:
    """{"board", "items": [{item, qty, parts, note}], "wires": [{part, pin, board, net, via}], "notes"}."""
    from . import app, hwcatalog
    from .appboards import OWN_BOARDS
    if board_id not in app.BOARDS and board_id not in OWN_BOARDS:
        raise ValueError(f"unknown board {board_id!r}; one of: {', '.join(app.BOARDS)}")
    b = app.BOARDS[board_id]
    w = app.resolve_parts(board_id, parts, own=own)
    mods = {m["id"]: m for m in hwcatalog.modules()}
    rows = [(b["label"] + " board", 1, "", "")]
    for q in w["bus"]:
        if q.get("bus") == "pin":
            for desc, qty, note in PIN_MODELS.get(q["model"], [(f"{q['model'].upper()} sensor", 1, "")]):
                rows.append((desc, qty, q["name"], note))
            continue
        m = mods.get(q.get("module") or f"generic_{q['model']}")
        desc = f"{m['vendor']} {m['name']}" if m and m.get("vendor") else (m["name"] if m else f"{q['model'].upper()} breakout")
        addr = f"I2C address 0x{q['address']:02X}" if isinstance(q.get("address"), int) else ""
        rows.append((desc, 1, q["name"], addr))
    seen = set()
    for g in w["gpio"]:
        if g.get("onboard"):
            continue
        if g["type"].startswith("_m"):   # a multi-pin part: once per part
            if g["of"] in seen:
                continue
            seen.add(g["of"])
            for desc, qty, note in _multi_items(g.get("kind"), g.get("driver"), g.get("params") or {}):
                rows.append((desc, qty, g["of"], note))
        elif not g["type"].startswith("_"):
            for desc, qty, note in _items_for(g):
                rows.append((desc, qty, g["name"], note))
    items = {}   # the same item for several parts: one row, quantities added
    for desc, qty, part, note in rows:
        it = items.setdefault((desc, note), {"item": desc, "qty": 0, "parts": [], "note": note})
        it["qty"] += qty
        if part and part not in it["parts"]:
            it["parts"].append(part)
    kinds = {}
    for g in w["gpio"]:
        kinds.setdefault(g.get("of", g["name"]), g.get("kind") or g["type"])
    pin_model = {q["name"]: q["model"] for q in w["bus"] if q.get("bus") == "pin"}
    wires = []
    for x in w["wires"]:
        kind, via = kinds.get(x["part"]), ""
        if kind == "led" and x["net"] == "SIG":
            via = f"{LED_R} ohm in series"
        elif kind == "sevenseg" and x["net"] == "SIG" and x["pin"] != "COM":
            via = "330 ohm in series"
        elif kind == "fan4" and x["pin"] == "TACH":
            via = "10 k pull-up to 3V3"
        elif kind == "fan4" and x["pin"] == "PWM":
            via = "1 k in series"
        elif kind in ("ntc", "ldr") and x["pin"] == "OUT":
            via = "divider middle: the fixed resistor to the other rail"
        elif pin_model.get(x["part"]) in ("dht22", "dht11") and x["net"] == "SIG":
            via = "10 k pull-up to 3V3"
        elif pin_model.get(x["part"]) == "ds18b20" and x["net"] == "SIG":
            via = "4.7 k pull-up to 3V3"
        elif pin_model.get(x["part"]) == "hcsr04" and x["pin"] == "ECHO":
            via = "1 k / 2 k divider (5 V echo)"
        wires.append({**x, "via": via})
    return {"board": b["label"], "board_id": board_id, "items": list(items.values()), "wires": wires,
            "notes": w["notes"], "pins_h": w["pins_h"]}


def items_csv(bom: dict) -> str:
    f = io.StringIO()
    out = csv.writer(f, lineterminator="\n")
    out.writerow(["item", "qty", "parts", "note"])
    for it in bom["items"]:
        out.writerow([it["item"], it["qty"], " ".join(it["parts"]), it["note"]])
    return f.getvalue()


def wires_csv(bom: dict) -> str:
    f = io.StringIO()
    out = csv.writer(f, lineterminator="\n")
    out.writerow(["part", "part pin", "board pin", "net", "in the line"])
    for x in bom["wires"]:
        out.writerow([x["part"], x["pin"], x["board"], x["net"], x["via"]])
    return f.getvalue()


def markdown(bom: dict, title: str = "") -> str:
    cell = lambda s: str(s).replace("|", "\\|")   # noqa: E731
    lines = [f"# {title or 'Parts and wiring'}", "",
             f"Board: {bom['board']}. Generated by `python -m simora bom` from the simulated parts (pins from "
             "Verino's pin solver); the extra parts are rules with their reason, a starting point for the bench.", "",
             "## Parts", "", "| Qty | Item | For | Note |", "|---:|---|---|---|"]
    for it in bom["items"]:
        lines.append(f"| {it['qty']} | {cell(it['item'])} | {cell(', '.join(it['parts']))} | {cell(it['note'])} |")
    lines += ["", "## Wires", "", "| Part | Part pin | Board pin | Net | In the line |", "|---|---|---|---|---|"]
    for x in bom["wires"]:
        lines.append(f"| {cell(x['part'])} | {cell(x['pin'])} | {cell(x['board'])} | {x['net']} | {cell(x['via'])} |")
    if bom["notes"]:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in bom["notes"]]
    return "\n".join(lines) + "\n"
