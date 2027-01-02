# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The page's or the assistant's parts resolved to pins and buses."""
import re


from .appboards import BOARDS


def pin_id(pin: str, board_id: str = "") -> int:
    """Verino's PinId: the GPIO number on ESP, port * 16 + pin on STM32 (PC13 = 45), port * 32 + pin on nRF52
    (P1.01 = 33) and the SAM D21 (PB8 = 40, by the board), (port - 1) * 32 + bit on i.MX RT (GPIO5_IO00 = 128)."""
    if m := re.fullmatch(r"GPIO([1-5])_IO(\d\d)", pin):
        return (int(m.group(1)) - 1) * 32 + int(m.group(2))
    if pin.startswith("GPIO"):
        return int(pin[4:])
    if re.fullmatch(r"P[A-K]\d{1,2}", pin):
        return (ord(pin[1]) - ord("A")) * (32 if is_sam(board_id) else 16) + int(pin[2:])
    if m := re.fullmatch(r"P([01])\.(\d{1,2})", pin):
        return int(m.group(1)) * 32 + int(m.group(2))
    raise ValueError(f"pin {pin!r}: GPIO<n>, P<port><n>, P<port>.<n> or GPIO<port>_IO<nn>")


def is_sam(board_id: str) -> bool:
    return str(BOARDS.get(board_id, {}).get("board", {}).get("platform", "")).startswith("samd21:")


HAND = ("sck", "mosi", "miso")   # the wires of an SPI part whose firmware sets up no SPI unit: it drives them by hand
HAND_I2C = ("sda", "scl")   # the same for an I2C part: `bus: i2c`, not a unit's number


def connections(p: dict, by_hand: bool = False) -> list:
    """The pins of a part that has more than one, or that hangs on an SPI bus: the names under which `pins` has them on the page of the user's own project."""
    from . import gpioparts, hwcatalog
    if p.get("type"):
        return list(gpioparts.roles(p)[1]) if p["type"] in gpioparts.MULTI else []
    if p.get("bus") == "i2c":
        return list(HAND_I2C)
    bus, spec = next(iter(hwcatalog.model_buses().get(p.get("model"), {"i2c": None}).items()))
    if bus == "pin":
        return (spec or {}).get("pins") or ["data"]
    return ["cs", *(HAND if by_hand else ()), *(["dc"] if "dc" in (spec or {}) else []), *(spec or {}).get("lines", [])] if bus == "spi" else []


def _own_pins(p: dict) -> dict:
    """`pins` of a chip model as the rest of this module has them: pin, pins, cs, dc, lines."""
    names, pins = connections(p), {k: v for k, v in (p.get("pins") or {}).items() if v}
    if p.get("type") or not names:
        return p
    q = {k: v for k, v in p.items() if k != "pins"}
    if names == ["data"]:
        q["pin"] = pins.get("data")
    elif names[0] != "cs":
        q["pins"] = pins
    else:
        q.update({k: pins.get(k) for k in ("cs", "dc") if k in names}, lines={k: pins.get(k) for k in names[1:] if k != "dc"}, pins={k: pins[k] for k in HAND if k in pins})
    return q


def resolve_parts(board_id: str, parts: list, own: dict | None = None) -> dict:
    """The page's or the assistant's parts -> bus parts, gpio parts with pins, notes and include/pins.h.
    A part is {name, model, address} (a chip), {name, module[, address]} (a breakout from the catalog) or
    {name, type[, pin]} (a simple part; Verino's pin solver picks a missing pin, ESP and STM32 boards).
    The board's own LEDs and buttons are added as gpio parts.
    own: the firmware is the user's (simora/ownproject.py), with its buses {name: {line: pin}} (simora/pinscan.py), and its pins are fixed: no solver, any
    pin of the chip; a part without one is left out, and key `open` says so."""
    from . import expanders, gpioparts, hwcatalog
    from .hwcatalog import morpho_place
    b = BOARDS[board_id]
    mods = {m["id"]: m for m in hwcatalog.modules()}
    bus, gpio, names, notes, open_ = [], [], set(), [], []
    i2c_own = {k: (v["sda"], v["scl"]) for k, v in (own or {}).items() if "sda" in v}
    spi_own = {k: v for k, v in (own or {}).items() if "sck" in v}
    for p in parts:
        if own is not None and p.get("model"):
            p = _own_pins(p)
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
            if own is not None:
                q.update({k: p[k] for k in ("bus", "pin", "pins", "cs", "dc", "lines") if p.get(k)})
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
        if own is not None:
            for q in spi_parts:
                q["bus"] = q["bus"] if q.get("bus") in spi_own else next(iter(spi_own), "spi")
                wires = q.pop("pins", None) or {}
                if spi_own:
                    continue
                q["pins"] = wires   # no unit is set up: the firmware drives them by hand
                if b["board"]["engine"] == "esp-emu":
                    open_.append(f"{q['name']}: your firmware has set up no SPI unit, and SPI by hand is too fast for this board's emulator (docs/limits.md)")
                elif "sck" not in wires or len(wires) < 2:
                    open_.append(f"{q['name']}: your firmware has set up no SPI unit, so it drives the wires itself: choose their pins (MOSI or MISO stays open where the part has none)")
                gpio += [{"name": f"{q['name']}_{role}", "type": f"_spi_{'clk' if role == 'sck' else role}", "pin": pin} for role, pin in wires.items()
                         if pin not in [g.get("pin") for g in gpio if g["type"].startswith("_spi_")]]   # parts may share them
            for k in dict.fromkeys(q["bus"] for q in spi_parts if spi_own):
                gpio += [{"name": f"{k}_{role}", "type": f"_spi_{role}", "pin": spi_own[k][line], "port": int(re.sub(r"\D", "", k))}
                         for role, line in (("clk", "sck"), ("mosi", "mosi"), ("miso", "miso")) if line in spi_own[k]]
        for role in ("clk", "mosi", "miso") if own is None else ():
            gpio.append({"name": f"spi_{role}", "type": f"_spi_{role}"})
        for q in spi_parts:
            gpio.append({"name": f"{q['name']}_cs", "type": "_cs", "of": q["name"], "model": q["model"], "role": "cs",
                         **({"pin": q["cs"]} if q.get("cs") else {})})
            if "dc" in (mbus[q["model"]].get("spi") or {}):   # a colour display's data/command pin
                gpio.append({"name": f"{q['name']}_dc", "type": "_dc", "of": q["name"], "model": q["model"], "role": "dc",
                             **({"pin": q["dc"]} if q.get("dc") else {})})
            for line in (mbus[q["model"]].get("spi") or {}).get("lines", []):   # outputs that the driver cannot do without (a radio's BUSY)
                gpio.append({"name": f"{q['name']}_{line}", "type": "_line", "of": q["name"], "model": q["model"], "role": line,
                             **({"pin": q["lines"][line]} if (q.get("lines") or {}).get(line) else {})})
    for q in [q for q in bus if own is not None and q not in spi_parts]:
        wires = q.pop("pins", None) or {}
        if q.get("bus") != "i2c":
            continue   # a unit of the chip: its own pins
        q["pins"] = wires
        if b["board"]["engine"] == "esp-emu":
            open_.append(f"{q['name']}: I2C by hand is too fast for this board's emulator (docs/limits.md)")
        elif set(wires) != set(HAND_I2C):
            open_.append(f"{q['name']}: your firmware drives this I2C bus by hand: choose its SDA and SCL pins")
        elif wires["sda"] == wires["scl"]:
            raise ValueError(f"part {q['name']}: SDA and SCL are both {wires['sda']}")
        gpio += [{"name": f"{q['name']}_{role}", "type": f"_i2c_{role}", "pin": pin} for role, pin in wires.items()
                 if (f"_i2c_{role}", pin) not in [(g["type"], g.get("pin")) for g in gpio]]   # parts share them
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
    sda, scl = b["i2c_pins"]
    i2c_kept = True
    if own is not None:
        from .pins import fits
        open_ += [f"{g['name']}: choose the pin that your firmware uses" for g in gpio if not g.get("pin")]
        gpio = [g for g in gpio if g.get("pin")]
        if bad := next((g for g in gpio if not fits(g["pin"], b["board"])), None):
            raise ValueError(f"part {bad['name']}: {b['label']} has no pin {bad['pin']}")
    elif any(not g.get("onboard") for g in gpio):   # the solver picks missing pins and checks given ones
        i2c = {"i2c_sda": ("i2c_sda", sda), "i2c_scl": ("i2c_scl", scl)}
        todo = [g for g in gpio if not g.get("onboard")]
        try:
            try:
                wired, notes = hwcatalog.wire(b["verino"], i2c, todo)
            except SystemExit as e:
                if "no free pin" not in str(e) or any(q.get("address") is not None for q in bus):
                    raise
                wired, notes = hwcatalog.wire(b["verino"], {}, todo)   # a small chip, no I2C part: its two pins are free
                i2c_kept = False
        except SystemExit as e:   # the solver's own message: no free pin, pin not capable, ...
            raise ValueError(str(e)) from None
        byname = {w["name"]: w for w in wired}
        gpio = [byname.get(g["name"], g) for g in gpio]
    used = {sda: "I2C SDA", scl: "I2C SCL"} if i2c_kept and own is None else {}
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
                     "3V3; the pin's own pull-up is weak), two pulses a turn")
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
    for q in bus:
        if q["model"] == "sx1262":
            notes.append(f"{q['name']}: connect the antenna before the first packet: sending without one can damage the module. Use a module for "
                         "your region's band; its data sheet says whether it has a TCXO (Sx1262::Config::tcxo) and whether DIO2 turns its "
                         "antenna switch. The other end in the simulation listens on 868.1 MHz, SF7, 125 kHz, private sync word")
        if q["model"] == "drv8830":
            notes.append(f"{q['name']}: the DRV8830's VCC (2.75 to 6.8 V) feeds the motor: use a supply that can give the "
                         "motor's current, 10 uF next to the chip, grounds joined; the sense resistor at ISENSE sets the "
                         "current limit (0.2 V / R)")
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
             "#pragma once", "#include <verino.h>", "", "namespace pins {"]
    if i2c_kept:
        lines += [f"constexpr vr::PinId I2C_SDA = {pin_id(sda, board_id)};   // {sda}", f"constexpr vr::PinId I2C_SCL = {pin_id(scl, board_id)};   // {scl}",
                  f"constexpr uint8_t I2C_PORT = {re.search(r'[0-9]+$', b['i2c'])[0]};   // {b['i2c'].upper()}"]
    else:
        lines.append("// no I2C pins: the board has too few pins, so the parts below took them")
    for g in gpio:
        lines.append(f"constexpr vr::PinId {g['name'].upper()} = {pin_id(g['pin'], board_id)};   // {'SPI ' + g['type'][5:].upper() if g['type'].startswith('_spi') else (g['model'] + ' ' + expanders.INT_LINE[g['model']].upper() if g['type'] == '_int' else g['model'] + ' ' + g['role'].upper() if g['type'] == '_line' else g.get('model')) or (g['driver'].upper() + ' ' + g['role'].upper() if g.get('driver') and g['driver'] not in gpioparts.NO_DRIVER else g['driver'] + ' ' + g['role'] if g.get('driver') else g['type'])} on {g['pin']}"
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
        elif g["type"] == "_line":
            next(x for x in bus if x["name"] == g["of"]).setdefault("lines", {})[g["role"]] = g["pin"]
        elif g["type"] == "_cs":   # an SPI part: its bus and chip select
            q = next(x for x in bus if x["name"] == g["of"])
            q["cs"] = g["pin"]
            if own is None:
                q["bus"] = f"{b.get('spi', 'spi')}{spi_port}"
        elif g["type"] == "_dc":
            next(x for x in bus if x["name"] == g["of"])["dc"] = g["pin"]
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
        elif g["type"] == "_int" and g["model"] == "drv8830":
            notes.append(f"{g['of']}: FAULTn is open drain: a 10 k pull-up to 3V3 (the pin's own pull-up is weak)")
        elif g["type"] == "_int" and g["model"] == "xpt2046":
            notes.append(f"{g['of']}: PENIRQ is low while the panel is touched, and during every measurement: ignore its "
                         "edges while the driver reads")
        elif g["type"] == "_int":
            notes.append(f"{g['of']}: INTA shows port A's interrupts; call interrupt_output(true, ...) (IOCON.MIRROR) "
                         "for port B's on the same pin; read_port() or captured() clears them")
    from .appsession import refused_parts
    if why := refused_parts(board_id, {"bus": bus, "gpio": gpio}):
        notes.insert(0, f"not simulated: {why}")
    drawn, rest = [q for q in bus if q.get("bus") != "pin"], [g for g in gpio + via if g["type"] not in gpioparts.MULTI]
    by_hand = [q for q in drawn if own is not None and q.get("bus") == "i2c"]
    drawn = [q for q in drawn if q not in by_hand]
    if i2c_own:   # each part's wires go to the pins of its bus
        first = next(iter(i2c_own))
        for q in drawn:
            if q["model"] not in {x["model"] for x in spi_parts} and q.get("bus") not in i2c_own:
                q["bus"] = first
        wires = [w for k, pins in i2c_own.items() for w in hwcatalog.wires(b["verino"], pins, [q for q in drawn if q["bus"] == k], [])]
        wires += hwcatalog.wires(b["verino"], b["i2c_pins"], [], rest)
    else:
        wires = hwcatalog.wires(b["verino"], b["i2c_pins"], drawn, rest)
    for q in by_hand:
        if len(q["pins"]) == 2:
            wires += hwcatalog.wires(b["verino"], (q["pins"]["sda"], q["pins"]["scl"]), [q], [])
    return {"bus": bus, "gpio": gpio + via, "notes": notes, **({"open": open_} if open_ else {}),
            **({"connections": {p["name"]: connections(p, not spi_own) for p in parts if connections(p)}} if own is not None else {}), "pins_h": "\n".join(lines),
            "wires": wires}
