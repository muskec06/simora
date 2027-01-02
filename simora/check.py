# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Scenario check: JSON Schema (schemas/) plus what a schema cannot say.

Each problem is one line that names the place ("steps[2].set.bme280.temperature_c") and what to change,
so a person or an agent can fix the file without reading this code. `simora check` and every run use it;
a run with problems stops before the engine starts (exit 2).
"""
import json
import re
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from . import data
from .faults import HOLD, can_fail, holds, mode_of
from .model import input_value
from .numicro import hand_bus, on_i2c
from .signals import Signal
from .stm32gen import family_of

SCHEMAS = data("schemas")
FORMAT = 1


SUPPLY = (1.5, 3.6)   # volts that the step `supply` takes
USB = ("plugged", "closed", "unplugged")   # states of the step `usb`
OWNER = {"usci": "Nuvoton's M031/M032", "serc": "a SAM D21"}   # of a UART that has a name of its own
ETHERNET_MODELS = ("w5500",)   # parts that carry the scenario's services (S2-08)


def has_transceiver(board: dict) -> bool:
    """Whether the UART's model knows when a byte is on the line, for `services.modbus.de`."""
    platform = str(board.get("platform", ""))
    return board.get("engine") == "qemu" or platform.endswith("nrf52840.repl") or "imxrt" in platform or platform.startswith("samd21:") or bool(family_of(platform))


def has_usb(board: dict) -> bool:
    """Whether the console can be the chip's USB unit (`uart: usb`)."""
    platform = str(board.get("platform", ""))
    if platform.startswith("stm32:"):
        from .stm32gen import chips, usb_unit
        return platform[6:].upper() in chips() and usb_unit(platform[6:].upper()) is not None
    return board.get("machine") in ("esp32c3", "esp32s3", *(("esp32c5", "esp32c6") if board.get("engine") == "esp-emu" else ()))


def has_supply(board: dict) -> bool:
    """Whether the step `supply` works on this board."""
    platform = str(board.get("platform", ""))
    return board.get("engine") == "qemu" or platform.startswith(("numicro:", "samd21:")) or platform.endswith("nrf52840.repl") or bool(family_of(platform))


def _validator(name: str) -> Draft202012Validator:
    resources = []
    for f in SCHEMAS.glob("*.schema.json"):
        schema = json.loads(f.read_text())
        resources += [(f.name, Resource.from_contents(schema)), (schema["$id"], Resource.from_contents(schema))]
    registry = Registry().with_resources(resources)
    return Draft202012Validator(json.loads((SCHEMAS / f"{name}.schema.json").read_text()), registry=registry)


class _Loader(yaml.SafeLoader):
    """YAML silently keeps the last of two equal keys: a second `steps:` would throw away every step above it."""

    def construct_mapping(self, node, deep=False):
        seen = {}
        for key, _ in node.value if isinstance(node, yaml.MappingNode) else ():
            if isinstance(key, yaml.ScalarNode) and key.tag != "tag:yaml.org,2002:merge":
                if key.value in seen:
                    raise yaml.constructor.ConstructorError(
                        f"while reading the mapping in line {node.start_mark.line + 1}", node.start_mark,
                        f"key {key.value!r} is there twice (first in line {seen[key.value]})", key.start_mark)
                seen[key.value] = key.start_mark.line + 1
        return super().construct_mapping(node, deep)


def _read(path: Path):
    return yaml.load(path.read_text(), Loader=_Loader)   # a SafeLoader


def _where(path) -> str:
    out = ""
    for p in path:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out or "(top level)"


def schema_problems(data, name: str) -> list:
    errors = sorted(_validator(name).iter_errors(data), key=lambda e: list(e.absolute_path))
    out = []
    for e in errors:
        # oneOf/anyOf: a branch that failed on the type itself is the wrong branch; among the others the
        # deepest error says what is really wrong; at the same depth a condition that applied ("then") does
        best = e
        while best.context:
            relevant = [c for c in best.context if not (c.validator == "type" and
                                                        list(c.absolute_path) == list(best.absolute_path))] or best.context
            best = max(relevant, key=lambda c: (len(list(c.absolute_path)), "then" in c.schema_path))
        msg = best.message
        if best.validator == "additionalProperties":
            msg = msg.replace("Additional properties are not allowed", "unknown key") + f"; known: {', '.join(best.schema.get('properties', {}))}"
        out.append(f"{_where(best.absolute_path)}: {msg}")
    return out


def load_board(sc: dict, base: Path):
    b = sc.get("board")
    if isinstance(b, str):
        path = base / b
        if not path.exists():
            return None, [f"board: file {b} not found"]
        try:
            return _read(path), []
        except yaml.YAMLError as ex:
            return None, [f"board: cannot read {b}: {ex}"]
    return b, []


ESP32_ADC_GPIOS = {32, 33, 34, 35, 36, 37, 38, 39, 0, 2, 4, 12, 13, 14, 15, 25, 26, 27}


def service_uart(board: dict, n) -> str:
    """The Renode unit that a service's `uart: n` means: i.MX RT LPUARTn, nRF52 uart0 and uart1, STM32 USARTn (also beside a console on its LPUART1)."""
    console = board.get("uart") or ""
    if isinstance(n, str):   # usci0, usci1 of an M031/M032, sercom0 to sercom5 of a SAM D21
        return n
    if "stm32" in str(board.get("platform", "")):
        return f"usart{n}"
    if str(board.get("platform", "")).startswith("numicro:"):
        return f"uart{n}"
    if str(board.get("platform", "")).startswith("samd21:"):
        return f"sercom{n}"
    return ("lpuart" if console.startswith("lpuart") else "uart" if console in ("uart0", "uart1") else "usart") + str(n)


def _numicro(board: dict, steps: list, base: Path) -> list:
    """What the M031/M032 model has no unit for yet is an error here, not a firmware that seems to fail."""
    from .engines.renode import adc_channel
    from .numicro import lacks, part
    out = []
    chip = part(board["platform"][8:])
    if not chip:
        out.append(f"board.platform: {board['platform'][8:]!r} is not a part number of Nuvoton's M031/M032 series (for example numicro:M032SE3AE)")
    buses = ("i2c0", "i2c1", "spi0", "qspi0", "usci0", "usci1")
    out += [f"board.parts {p['name']}: {p['bus']} is not a bus of the M031/M032 (use {', '.join(buses)})"
            for p in board.get("parts", []) if p["bus"] not in ("pin", "spi", *buses)]
    out += [f"board.parts: {u} carries I2C or SPI, not both" for u in ("usci0", "usci1") if len({on_i2c(p) for p in board.get("parts", []) if p["bus"] == u}) > 1]
    if chip and chip["pins"]:   # what this part has not, though the series does
        out += [f"board.parts {p['name']}: the {chip['name']} has no {p['bus']}" for p in board.get("parts", []) if p["bus"] in buses and lacks(chip, p["bus"])]
        if lacks(chip, str(board.get("uart") or "uart0")):
            out.append(f"board.uart: the {chip['name']} has no {board['uart']}")
        out += [f"board.uart_wires: the {chip['name']} has no {service_uart(board, n)}" for pair in board.get("uart_wires", []) for n in pair if lacks(chip, service_uart(board, n))]
        used = {pin for pin in re.findall(r"\bP[A-H]\d{1,2}\b", json.dumps([board, steps]))}
        out += [f"{pin}: the {chip['name']} has no such pin" for pin in sorted(used - chip["pins"])]
    for i, st in enumerate(steps):
        for pin, v in (st.get("analog") or {}).items():
            if adc_channel(pin, "m031") is None:
                out.append(f"steps[{i}].analog.{pin}: not an input of the ADC (PB0..PB15) or the comparators (PA10, PA11) of the M031/M032")
            if isinstance(v, dict):
                out += [f"steps[{i}].analog.{pin}: {m}" for m in analog_signal_problems(v, base, "renode")]
    return out


def _samd21(board: dict, steps: list, base: Path) -> list:
    """What this SAM D21 does not have."""
    from .engines.renode import adc_channel
    from .samd21 import lacks, part
    name = board["platform"][7:]
    chip = part(name)
    if not chip:
        return [f"board.platform: {name!r} is not a part number of the SAM D21 (for example samd21:ATSAMD21G18A)"]
    units = [f"sercom{n}" for n in range(6) if not lacks(chip, f"sercom{n}")]
    out = [f"board.parts {p['name']}: {p['bus']} is not a bus of the {chip['name']} (use {', '.join(units)})"
           for p in board.get("parts", []) if p["bus"] not in ("pin", *units) and not (p["bus"] in ("i2c", "spi") and p.get("pins"))]
    out += [f"board.parts: {u} carries I2C or SPI, not both" for u in units if len({on_i2c(p) for p in board.get("parts", []) if p["bus"] == u}) > 1]
    if board.get("uart") not in units:
        out.append(f"board.uart: {board.get('uart')} is not a UART of the {chip['name']} (use {', '.join(units)})")
    used = {pin for pin in re.findall(r"\bP[A-H]\d{1,2}\b", json.dumps([board, steps]))}
    out += [f"{pin}: the {chip['name']} has no such pin" for pin in sorted(used - chip["pins"])]
    for i, st in enumerate(steps):
        for pin, v in (st.get("analog") or {}).items():
            if adc_channel(pin, "samd21") is None:
                out.append(f"steps[{i}].analog.{pin}: not an analog input (AIN0 to AIN19) of the {chip['name']}")
            if isinstance(v, dict):
                out += [f"steps[{i}].analog.{pin}: {m}" for m in analog_signal_problems(v, base, "renode")]
    return out


def check(scenario: Path, models_dir: Path | None = None) -> tuple[dict, dict, list]:
    """Returns (scenario, board, problems)."""
    from .pins import example, fits, parse
    from . import model   # late: model imports yaml only
    models_dir = models_dir or model.MODELS
    try:
        sc = _read(scenario)
    except (OSError, yaml.YAMLError) as ex:
        return {}, {}, [f"{scenario}: cannot read: {ex}"]
    if not isinstance(sc, dict):
        return {}, {}, ["(top level): a scenario is a mapping with board, firmware and steps"]
    problems = schema_problems(sc, "scenario")
    if sc.get("live") is True:   # a live session has no steps
        problems = [x for x in problems if not x.startswith("steps:") and "'steps' is a required" not in x]
    board, p = load_board(sc, scenario.parent)
    problems += p
    if isinstance(sc.get("board"), str) and isinstance(board, dict):
        problems += [f"board ({sc['board']}).{x}" for x in schema_problems(board, "board")]
    if problems or not isinstance(board, dict):
        return sc, board or {}, problems

    # parts: models exist, inputs exist and are in range
    specs = {}
    for i, part in enumerate(board.get("parts", [])):
        f = models_dir / f"{part['model']}.yaml"
        if str(part["model"]).startswith("labwired."):
            from . import labwired
            try:
                specs[part["name"]] = labwired.load(part["model"].split(".", 1)[1]).spec
            except (FileNotFoundError, labwired.Unsupported) as ex:
                problems.append(f"board.parts[{i}].model: {ex}")
                continue
            problems += input_problems(specs[part["name"]], part.get("set", {}), f"board.parts[{i}].set", scenario.parent)
            problems += _wiring(part, specs[part["name"]], board.get("engine"), f"board.parts[{i}]")
            continue
        if not f.exists():
            known = sorted(x.stem for x in models_dir.glob("*.yaml"))
            problems.append(f"board.parts[{i}].model: {model.no_model(str(part['model']), known)}")
            continue
        specs[part["name"]] = yaml.safe_load(f.read_text())
        problems += input_problems(specs[part["name"]], part.get("set", {}), f"board.parts[{i}].set", scenario.parent)
        problems += _wiring(part, specs[part["name"]], board.get("engine"), f"board.parts[{i}]")
        for pin in [part.get(k) for k in ("cs", "dc", "pin")] + [*part.get("pins", {}).values(), *part.get("lines", {}).values()]:
            if parse(str(pin), board.get("engine")) is not None and not fits(str(pin), board):
                problems.append(f"board.parts[{i}]: only the {'SAM D21' if board.get('engine') == 'renode' else 'ESP32-S3'} has a {pin}")
        for line, pin in part.get("lines", {}).items():
            if line not in specs[part["name"]].get("lines", {}):
                problems.append(f"board.parts[{i}].lines.{line}: {part['model']} has no line {line!r} "
                                f"(lines: {', '.join(specs[part['name']].get('lines', {})) or 'none'})")
            elif parse(pin, board.get("engine")) is None:
                problems.append(f"board.parts[{i}].lines.{line}: {pin!r} is not a pin of a "
                                f"{board.get('engine')} board ({example(board.get('engine'))})")
    names = [p["name"] for p in board.get("parts", [])]
    for dup in {n for n in names if names.count(n) > 1}:
        problems.append(f"board.parts: name {dup!r} used twice")
    problems += _muxes(board.get("parts", []))

    # firmware
    fw = scenario.parent / sc["firmware"]
    if not fw.exists():
        problems.append(f"firmware: {sc['firmware']} not found (build it first)")

    # steps
    last_at = 0.0
    from .runner import seconds
    for i, st in enumerate(sc.get("steps") or []):
        where = f"steps[{i}]"
        if "at" in st and "after" in st:
            problems.append(f"{where}: at is a time of the run, after one since the step before: one of them")
        if "at" in st:
            at = seconds(st["at"])
            if at < last_at:
                problems.append(f"{where}.at: {st['at']} is earlier than a previous step ({last_at:g} s); "
                                f"steps run in order")
            last_at = max(last_at, at)
        for part, inputs in st.get("set", {}).items():
            if part not in specs and part not in names:
                problems.append(f"{where}.set.{part}: no part {part!r} on the board (parts: {', '.join(names) or 'none'})")
            elif part in specs:
                problems += input_problems(specs[part], inputs, f"{where}.set.{part}", scenario.parent)
        for part, fault in st.get("fault", {}).items():
            mode = mode_of(fault)
            p = next((p for p in board.get("parts", []) if p["name"] == part), None)
            if p is None:
                problems.append(f"{where}.fault.{part}: no part {part!r} on the board (parts: {', '.join(names) or 'none'})")
            elif not can_fail(p):
                problems.append(f"{where}.fault.{part}: only parts on an I2C or SPI bus can fail; use drive or analog for a pin")
            elif mode in HOLD and mode not in holds(p, board.get("engine")):
                problems.append(f"{where}.fault.{part}: {mode} is for I2C parts, not on the C5 and C6")
            elif isinstance(fault, dict) and "pins" in p:
                problems.append(f"{where}.fault.{part}: after_bytes is for parts on an I2C unit of the chip (docs/limits.md)")
        e = st.get("expect", {})
        if "uart" in e:
            try:
                re.compile(e["uart"])
            except re.error as ex:
                problems.append(f"{where}.expect.uart: not a valid regular expression: {ex}")
        if "display" in e:
            dev = e["display"]["device"]
            shown = [p["name"] for p in board.get("parts", []) if "display" in specs.get(p["name"], {})]
            if dev not in shown:
                problems.append(f"{where}.expect.display.device: {dev!r} is not a display part "
                                f"(display parts: {', '.join(shown) or 'none'})")
            if not any(k in e["display"] for k in ("powered", "lit", "sha256", "text", "backlight")):
                problems.append(f"{where}.expect.display: say what to check: powered, lit {{min, max}}, sha256, text or backlight")
            if "text" in e["display"]:
                if specs.get(dev, {}).get("display", {}).get("kind") != "text":
                    problems.append(f"{where}.expect.display.text: {dev!r} is not a character display")
                try:
                    re.compile(e["display"]["text"])
                except re.error as ex:
                    problems.append(f"{where}.expect.display.text: not a valid regular expression: {ex}")
        if "motor" in e:
            turning = [p["name"] for p in board.get("parts", []) if "motor" in specs.get(p["name"], {})]
            if e["motor"]["device"] not in turning:
                problems.append(f"{where}.expect.motor.device: {e['motor']['device']!r} is not a motor driver chip "
                                f"(motor drivers: {', '.join(turning) or 'none'})")
        for kind in ("i2c", "spi"):
            if kind not in e:
                continue
            dev = e[kind]["device"]
            on_bus = [p["name"] for p in board.get("parts", []) if ("i2c" if on_i2c(p) else p["bus"].replace("usci", "spi").replace("sercom", "spi")).count(kind)]
            if dev not in names:
                problems.append(f"{where}.expect.{kind}.device: no part {dev!r} on the board "
                                f"(parts: {', '.join(names) or 'none'})")
            elif dev not in on_bus:
                problems.append(f"{where}.expect.{kind}.device: {dev!r} is not on an {kind.upper()} bus "
                                f"({kind.upper()} parts: {', '.join(on_bus) or 'none'})")
        for kind, f in (("file", st.get("file")), ("expect.file", e.get("file"))):
            if f and f["device"] not in names:
                problems.append(f"{where}.{kind}.device: no part {f['device']!r} on the board (parts: {', '.join(names) or 'none'})")
        mb = (sc.get("services", {}).get("modbus") or {}).get("devices", {})
        for kind, dev in (("modbus", st.get("modbus", {}).get("device")), ("expect.modbus", e.get("modbus", {}).get("device"))):
            if dev is not None and dev not in mb:
                problems.append(f"{where}.{kind}.device: no Modbus device {dev!r} under services.modbus.devices "
                                f"(devices: {', '.join(mb) or 'none'})")
    problems += _esp_emu(board, sc.get("services", {}))
    for key in ("timer_hz", "timer_hz_apb2", "systick_hz", "uart_hz", "hse_hz", "mips"):
        if board.get(key) and board.get("engine") != "renode":
            problems.append(f"board.{key}: only for renode boards")
    if str(board.get("platform", "")).startswith("numicro:"):
        problems += _numicro(board, sc.get("steps") or [], scenario.parent)
    if str(board.get("platform", "")).startswith("samd21:"):
        problems += _samd21(board, sc.get("steps") or [], scenario.parent)
    if str(board.get("platform", "")).startswith("stm32:"):   # a platform generated from stm32-data (S2-22)
        from .stm32gen import FAMILIES, load
        try:
            fam = load(board["platform"][6:])["family"]
            if fam not in FAMILIES:
                problems.append(f"board.platform: family {fam} has no Simora rules yet "
                                f"(supported: {', '.join(sorted(FAMILIES))})")
        except ValueError as ex:
            problems.append(f"board.platform: {ex}")
    has_eth = any(p.get("model") in ETHERNET_MODELS for p in board.get("parts", []))
    if board.get("serve") and not ((board.get("engine") in ("qemu", "esp-emu") and board.get("network") == "user") or has_eth):
        problems.append("board.serve: needs an ESP32 board with network: user or an Ethernet part (w5500)")
    services = sc.get("services", {})
    eth = [p["name"] for p in board.get("parts", []) if p.get("model") in ETHERNET_MODELS]
    nat = board.get("engine") in ("qemu", "esp-emu") and board.get("network") == "user"
    has_net = nat or bool(eth)
    if "wifi" in board and (board.get("engine") != "esp-emu" or not nat):
        problems.append("board.wifi: needs engine: esp-emu with network: user (QEMU has no Wi-Fi)")
    if "espnow" in services and not (board.get("engine") == "qemu" and board.get("network") == "user"):
        problems.append("services.espnow: needs a qemu board with network: user (Verino's simulation build carries "
                        "ESP-NOW over QEMU's Ethernet)")
    if "lora" in services and not any(p.get("model") == "sx1262" for p in board.get("parts", [])):
        problems.append("services.lora: the board has no LoRa radio (model sx1262)")
    if "ble" in services and board.get("engine") not in ("qemu", "esp-emu"):
        problems.append("services.ble: needs an ESP32 board")
    mbus = services.get("modbus")
    if mbus and board.get("engine") == "renode" and board.get("uart") == service_uart(board, mbus["uart"]):
        problems.append(f"services.modbus.uart: {board['uart']} is the console (board.uart); use another UART")
    if mbus and board.get("engine") == "qemu" and mbus["uart"] == 1 and "ble" in services:
        problems.append("services.modbus.uart: UART1 carries the BLE controller; use UART2")
    from .numicro import lacks, part
    numicro = str(board.get("platform", "")).startswith("numicro:")
    if numicro and mbus and "de" in mbus and isinstance(mbus["uart"], str):
        problems.append("services.modbus.de: a transceiver is modelled on UART0 to UART7 only, not on the USCI")
    if numicro and (chip := part(board["platform"][8:])):
        used = [(f"services.{k}.uart", services[k]["uart"]) for k in ("modbus", "gps", "modem") if "uart" in (services.get(k) or {})]
        used += [("send line", st["send"]["line"]["uart"]) for st in sc.get("steps") or [] if "line" in st.get("send", {})]
        problems += [f"{where}: the {chip['name']} has no {service_uart(board, n)}" for where, n in dict.fromkeys(used) if lacks(chip, service_uart(board, n))]
    if mbus and "de" in mbus and not numicro and not has_transceiver(board):
        problems.append("services.modbus.de: on the ESP32, S3 and C3, the STM32, the nRF52840, the i.MX RT1064, the SAM D21 and Nuvoton's M031/M032 only")
    if not has_transceiver(board) and not numicro:
        problems += [f"services.{k}.baud: on the ESP32, S3 and C3, the STM32, the nRF52840, the i.MX RT1064, the SAM D21 and Nuvoton's M031/M032 only" for k in ("modbus", "gps", "modem") if "baud" in (services.get(k) or {})]
    problems += [f"services.{k}.baud: not on the USCI" for k in ("modbus", "gps", "modem") if "baud" in (services.get(k) or {}) and str(services[k].get("uart")).startswith("usci")]
    sam = str(board.get("platform", "")).startswith("samd21:")
    problems += [f"services.{k}.uart: {u} is a unit of {OWNER[u[:4]]}" for k in ("modbus", "gps", "modem")
                 if isinstance(u := (services.get(k) or {}).get("uart"), str) and not (sam if u.startswith("sercom") else numicro)]
    if not numicro:
        problems += [f"{where}: only on Nuvoton's M031/M032" for where, used in (
            ("board.uart_wires", "uart_wires" in board), ("board.pin_wires", "pin_wires" in board),
            ("send line", any("line" in st.get("send", {}) for st in sc.get("steps") or []))) if used]
    gps = services.get("gps")
    if gps and board.get("engine") == "renode" and board.get("uart") == service_uart(board, gps["uart"]):
        problems.append(f"services.gps.uart: {board['uart']} is the console (board.uart); use another UART")
    if gps and mbus and gps["uart"] == mbus["uart"]:
        problems.append("services.gps.uart: the Modbus service already uses that UART")
    if gps and board.get("engine") == "qemu" and gps["uart"] == 1 and "ble" in services:
        problems.append("services.gps.uart: UART1 carries the BLE controller; use UART2")
    modem = services.get("modem")
    if "timing" in board and board.get("lenient"):
        problems.append("board.timing: lenient: true leaves no timing to check; give one of them")
    if board.get("uart") == "usb" and not has_usb(board):
        problems.append("board.uart: usb is the USB serial unit of the ESP32-C3, S3, C5 and C6, or the full-speed unit of an STM32 that has one (stm32:<CHIP>)")
    if modem and board.get("engine") == "renode" and board.get("uart") == service_uart(board, modem["uart"]):
        problems.append(f"services.modem.uart: {board['uart']} is the console (board.uart); use another UART")
    if modem and board.get("engine") == "qemu" and modem["uart"] == 1 and "ble" in services:
        problems.append("services.modem.uart: UART1 carries the BLE controller; use UART2")
    for other in ("gps", "modbus"):
        if modem and services.get(other) and services[other]["uart"] == modem["uart"]:
            problems.append(f"services.modem.uart: the {other} service already uses that UART")
    if modem:   # the modem's own TCP stack reaches the services: no board network needed
        has_net = True
    if set(services) - {"ble", "modbus", "can", "gps", "modem", "lora"} and not has_net:   # BLE, Modbus, GPS (UARTs), CAN and LoRa need no network
        problems.append("services: need an ESP32 board with network: user (the device reaches them over the emulator's NAT) "
                        "or an Ethernet part (model w5500)")
    for i, st in enumerate(sc.get("steps") or []):
        if board.get("engine") != "renode" and any(isinstance(v, dict) for v in st.get("drive", {}).values()):
            problems.append(f"steps[{i}].drive: a square wave needs a Renode board (STM32, i.MX RT, nRF52840, SAM D21, Nuvoton)")
        names = list(st.get("drive", {})) + ([st["expect"]["pin"]["name"]] if "pin" in st.get("expect", {}) else []) \
            + [st["expect"][k]["pin"] for k in ("pwm", "ws2812", "dac") if k in st.get("expect", {})]
        for n in names:
            if not fits(n, board):
                problems.append(f"steps[{i}]: pin {n!r} is not a pin of a {board.get('engine')} board "
                                f"({example(board.get('engine'))})")
        if "request" in st:
            h = st["request"].get("http") or st["request"].get("ws")
            if h["port"] not in board.get("serve", []):
                problems.append(f"steps[{i}].request.{next(iter(st['request']))}.port: {h['port']} is not in board.serve "
                                f"({', '.join(map(str, board.get('serve', []))) or 'empty'})")
        if "usb" in st and board.get("uart") != "usb":
            problems.append(f"steps[{i}].usb: the cable of the USB serial unit needs board.uart: usb")
        if "usb" in st and board.get("engine") == "esp-emu":
            problems.append(f"steps[{i}].usb: esp-emulator's computer is always there, so the cable cannot be pulled; the C3 and S3 have it with engine: qemu")
        if "supply" in st and not has_supply(board):
            problems.append(f"steps[{i}].supply: the supply voltage is modelled on the STM32, the M031/M032, the SAM D21, the nRF52840, the ESP32, S3 and C3")
        if "analog" in st and not str(board.get("platform", "")).startswith(("numicro:", "samd21:")):
            from .engines.renode import adc_channel
            nrf = board.get("platform", "").endswith("nrf52840.repl")
            fam = "nrf52" if nrf else family_of(board.get("platform", ""))
            for pin, v in st["analog"].items():
                if isinstance(v, dict):
                    problems += [f"steps[{i}].analog.{pin}: {m}" for m in analog_signal_problems(v, scenario.parent, board.get("engine"))]
            if board.get("engine") == "qemu":
                s3 = board.get("machine") == "esp32s3"
                c3 = board.get("machine") == "esp32c3"
                for pin in st["analog"]:
                    gp = parse(pin, "qemu")
                    if c3:
                        if gp is None or not 0 <= gp <= 5:
                            problems.append(f"steps[{i}].analog.{pin}: not an ADC pin of the ESP32-C3 (GPIO0..GPIO4 are ADC1, GPIO5 is ADC2)")
                    elif s3 and (gp is None or not 1 <= gp <= 20):
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC pin of the ESP32-S3 (GPIO1..GPIO20)")
                    elif not s3 and gp not in ESP32_ADC_GPIOS:
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC pin of the ESP32 (ADC1: GPIO32..GPIO39; "
                                        "ADC2: GPIO0, 2, 4, 12, 13, 14, 15, 25, 26, 27)")
            elif board.get("engine") == "esp-emu":
                from .engines.espemu import ADC1, adc_channel
                for pin in st["analog"]:
                    if (pads := ADC1.get(board.get("machine"))) and adc_channel(board["machine"], parse(pin, "esp-emu")) is None:
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC pin of the ESP32-{board['machine'][5:].upper()} (GPIO{pads[0]}..GPIO{pads[-1]})")
            elif "imxrt" in board.get("platform", "") and board.get("engine") == "renode":
                from .engines.renode import imxrt_adc
                for pin in st["analog"]:
                    if imxrt_adc(pin) is None:
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC input of the i.MX RT1064 "
                                        "(GPIO1_IO12, IO13, IO16..IO31; see IMXRT_ADC in simora/engines/renode.py)")
            else:
                if not (board.get("engine") == "renode" and fam in ("f4", "f1", "l4", "g0", "g4", "c0", "f7", "h7", "nrf52")):
                    problems.append(f"steps[{i}].analog: analog inputs need an STM32F4, F7, H7, F1, L4, G4, G0 or C0 board on Renode "
                                    "(platform stm32:STM32F4..., F1..., L4..., G4..., G0..., C0... or stm32f4.repl) or an esp32s3 board on QEMU")
                for pin in st["analog"]:
                    if nrf and adc_channel(pin, fam) is None:
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC input of the nRF52840 (P0.02..P0.05, P0.28..P0.31)")
                    elif not nrf and adc_channel(pin, fam or "f4") is None:
                        problems.append(f"steps[{i}].analog.{pin}: not an ADC1 input of the {(fam or 'f4').upper()} "
                                        "(G0: PA0-PA7, PB0-PB2, PB7; F4, F1: PA0-PA7, PB0-PB1, PC0-PC5; L4: see simora/engines/renode.py L4_ADC, G4: G4_ADC, C0: C0_ADC)")
        if "link" in st and board.get("engine") == "esp-emu" and not eth:
            problems.append(f"steps[{i}].link: esp-emulator's access point cannot be switched off; use an Ethernet part (w5500)")
        elif "link" in st and not has_net:
            problems.append(f"steps[{i}].link: needs a qemu board with network: user or an Ethernet part (w5500)")
        if "ble" in st and "ble" not in services:
            problems.append(f"steps[{i}].ble: the scenario has no ble service (add services.ble)")
        for kind in ("http", "mqtt", "espnow", "ble", "lora"):
            if kind in st.get("expect", {}) and kind not in services:
                problems.append(f"steps[{i}].expect.{kind}: the scenario has no {kind} service (add services.{kind})")
            if kind in st.get("send", {}) and kind not in services:
                problems.append(f"steps[{i}].send.{kind}: the scenario has no {kind} service (add services.{kind})")
        e = st.get("expect", {})
        for key in ("path", "body"):
            if key in e.get("http", {}):
                try:
                    re.compile(e["http"][key])
                except re.error as ex:
                    problems.append(f"steps[{i}].expect.http.{key}: not a valid regular expression: {ex}")
        for kind in ("espnow", "lora"):
            try:
                re.compile(e.get(kind, {}).get("data", ""))
            except re.error as ex:
                problems.append(f"steps[{i}].expect.{kind}.data: not a valid regular expression: {ex}")
        if "payload" in e.get("mqtt", {}):
            try:
                re.compile(e["mqtt"]["payload"])
            except re.error as ex:
                problems.append(f"steps[{i}].expect.mqtt.payload: not a valid regular expression: {ex}")
    if "power_time" in sc and board and board.get("engine") == "esp-emu":
        problems.append("power_time: not on esp-emulator, which does not tell when the chip idles or sleeps")
    if "radio" in (sc.get("power_time") or {}) and board and board.get("engine") != "qemu":
        problems.append("power_time: radio is known on the ESP32, S3 and C3 (engine qemu) only")
    if "coverage" in sc and board and board.get("engine") == "esp-emu":
        problems.append("coverage: not on esp-emulator, which does not tell what runs")
    if "stacks" in sc and board and board.get("engine") == "esp-emu":
        problems.append("stacks: not on esp-emulator, whose RAM cannot be read from outside")
    if "heap" in sc and board and board.get("engine") == "esp-emu":
        problems.append("heap: not on esp-emulator, whose RAM cannot be read from outside")
    if (want := sc.get("battery")) and board:
        from .battery import chip_of, table
        if board.get("engine") == "esp-emu":
            problems.append("battery: not on esp-emulator, which does not tell when the chip idles or sleeps")
        elif not chip_of(board):
            problems.append(f"battery: no data sheet currents for this chip; known: {', '.join(table())}")
        if "days" in want and "mah" not in want:
            problems.append("battery: days needs mah, the battery's capacity")
        if "from" in want and "timeout" in sc and seconds(want["from"]) >= seconds(sc["timeout"]):
            problems.append("battery: from is not before the timeout")
    if "flash_store" in sc and "flash_years" not in sc:
        problems.append("flash_store: only with flash_years")
    if "flash_store" in sc and board and board.get("engine") in ("qemu", "esp-emu"):
        problems.append("flash_store: not on the ESP32 family, where the image's partition table tells it")
    if "flash_years" in sc and board and board.get("engine") == "esp-emu" and any("power" in st for st in sc.get("steps", [])):
        problems.append("flash_years: not with power steps on esp-emulator, whose flash is seen only at its end")
    if "timeout" in sc and seconds(sc["timeout"]) < last_at:
        problems.append(f"timeout: {sc['timeout']} ends before the last step's at ({last_at:g} s)")
    return sc, board, problems


BUSES = {"qemu": {"i2c": ("i2c0", "i2c1"), "spi": ("spi2", "spi3")}, "esp-emu": {"i2c": ("i2c0",), "spi": ("spi2", "spi3")}}


def _esp_emu(board: dict, services: dict) -> list:
    """Engine esp-emu needs the pads of every bus with parts; what it does not do yet is said."""
    from .engines.espemu import GPIOS
    from .pins import example, parse
    if board.get("engine") == "esp-emu" and board.get("machine") not in GPIOS:
        return [f"board.machine: engine esp-emu runs {', '.join(GPIOS)}"]
    if board.get("engine") != "esp-emu" and board.get("machine") in ("esp32c5", "esp32c6"):
        return [f"board.engine: {board['machine']} runs on engine esp-emu only"]
    if "adc_calibrated" in board and (board.get("engine") != "qemu" or board.get("machine", "esp32") not in ("esp32", "esp32s3")):
        return ["board.adc_calibrated: only for the ESP32 and the ESP32-S3 on QEMU"]
    if board.get("engine") != "esp-emu":
        return ["board.buses: only for esp-emu boards"] if "buses" in board else []
    out = [f"board.{k}: not for esp-emu boards" for k in ("platform", "uart", "psram_mb", "psram_octal", "icount")
           if k in board and (k != "uart" or board[k] != "usb")]
    out += [f"services.{k}: not on esp-emu boards yet" for k in ("espnow",) if k in services]
    if "can" in services and "can0" not in board.get("buses", {}):
        out.append("board.buses: services.can needs the pads of the CAN controller (e.g. can0: {tx: GPIO4, rx: GPIO5})")
    for k in ("gps", "modem", "modbus"):
        if k in services and services[k].get("uart") != 1:
            out.append(f"services.{k}.uart: esp-emu boards have services on UART1")
        elif k in services and "uart1" not in board.get("buses", {}):
            out.append(f"board.buses: services.{k} needs the pads of UART1 (e.g. uart1: {{tx: GPIO4, rx: GPIO5}})")
    out += [f"board.parts.{p['name']}: {p['model']} is clocked faster than esp-emu hands a pin change to a part (2 to 7 us)"
            for p in board.get("parts", []) if p["bus"] == "pin" and set(p.get("pins", {})) not in (set(), {"trig", "echo"})]
    for bus, lines in board.get("buses", {}).items():
        out += [f"board.buses.{bus}.{k}: {pin!r} is not a pin of an esp-emu board ({example('esp-emu')})"
                for k, pin in lines.items() if parse(pin, "esp-emu") not in GPIOS[board["machine"]]]
    used = {p["bus"] for p in board.get("parts", []) if p["bus"] not in ("pin", "i2c", "spi")}
    return out + [f"board.buses: {b} has parts but no pads (e.g. {b}: "
                  + ("{sda: GPIO6, scl: GPIO7})" if b.startswith("i2c") else "{sck: GPIO21, mosi: GPIO19, miso: GPIO20})")
                  for b in sorted(used - set(board.get("buses", {}))) if b in ("i2c0", "spi2", "spi3")]


def _wiring(part: dict, spec: dict, engine: str, where: str) -> list:
    """Bus fields match the bus kind, the model speaks that bus, the chip select is a pin of the board."""
    from .pins import example, parse
    if part["bus"] == "pin":   # a single-wire sensor (DHT22): its data pin, a model with a pin bus, QEMU
        out = []
        if "pin" not in spec.get("bus", {}):
            out.append(f"{where}.bus: model {spec['name']} is not a single-wire sensor (it has: {', '.join(spec.get('bus', {}))})")
        two = spec.get("bus", {}).get("pin", {}).get("pins")   # e.g. [trig, echo]
        if two:
            if sorted((part.get("pins") or {})) != sorted(two):
                out.append(f"{where}: {spec['name']} needs pins {{{', '.join(f'{k}: GPIO..' for k in two)}}}")
            got = list((part.get("pins") or {}).values())
        elif "pin" not in part:
            out.append(f"{where}: a pin part needs pin (its data GPIO, e.g. {example(engine).split('..')[0]})")
            got = []
        else:
            got = [part["pin"]]
        for x in got:
            try:
                parse(x, engine)
            except ValueError as e:
                out.append(f"{where}.pins: {e}")
        if engine not in ("qemu", "renode", "esp-emu"):
            out.append(f"{where}: single-wire sensors run on the QEMU, Renode and esp-emu boards")
        if "address" in part or "cs" in part:
            out.append(f"{where}: a pin part has neither address nor cs")
        return out
    by_hand, lines = part["bus"] in ("i2c", "spi"), {"i2c": ("sda", "scl"), "spi": ("sck", "mosi", "miso")}.get(part["bus"], ())
    out = [f"{where}.{k}: a part on {part['bus']} uses that unit's own pins, which the firmware sets up"
           + ("; SPI on pins that the firmware drives by hand: bus: spi" if k == "pins" and part["bus"].startswith(("spi", "qspi", "usci", "sercom")) else
              "; I2C on pins that the firmware drives by hand: bus: i2c" if k == "pins" and on_i2c(part) else "")
           for k in ("pin", "pins") if k in part and not (by_hand and k == "pins")]
    if by_hand:
        pins = part.get("pins") or {}
        if part["bus"] == "i2c" and set(pins) != set(lines):
            out.append(f"{where}: bus: i2c is I2C on pins that the firmware drives by hand; it needs pins: {{sda: .., scl: ..}}. For the chip's own I2C unit give its number (i2c0, i2c1)")
        elif part["bus"] == "spi" and not {"sck"} <= set(pins) <= set(lines):
            out.append(f"{where}: bus: spi is SPI on pins that the firmware drives by hand; it needs pins: {{sck: .., mosi: .., miso: ..}} (leave out what is not "
                       "wired). For the chip's own SPI unit give its number (spi1, spi2)")
        used = [*pins.values(), part.get("cs"), part.get("dc")]
        out += [f"{where}.pins.{k}: {x!r} is not a pin of a {engine} board ({example(engine)})" for k, x in pins.items() if parse(x, engine) is None]
        out += [f"{where}: {x} is given twice" for x in sorted({x for x in used if x and used.count(x) > 1})]
        if engine == "esp-emu":
            out.append(f"{where}: {part['bus'].upper()} on pins that the firmware drives by hand is clocked faster than esp-emu hands a pin change to a part (2 to 7 us)")
    model_buses = list(spec.get("bus", {}))
    kind = ("i2c" if on_i2c(part) or part["bus"].startswith(("usci", "sercom")) and "cs" not in part and "spi" not in model_buses
            else "spi" if part["bus"].startswith(("lpspi", "qspi", "usci", "sercom")) else part["bus"][:3])
    if kind not in model_buses:
        out.append(f"{where}.bus: model {spec['name']} has no {kind.upper()} interface "
                   f"(it has: {', '.join(model_buses) or 'none'})")
    allowed = BUSES.get(engine, {}).get(kind)
    if allowed and not by_hand and part["bus"] not in allowed:
        out.append(f"{where}.bus: {part['bus']} is not a {kind.upper()} bus of the {engine} board "
                   f"(use {' or '.join(allowed)})")
    if kind == "i2c":
        if "address" not in part:
            out.append(f"{where}: an I2C part needs address (its 7-bit bus address)")
        if "cs" in part:
            out.append(f"{where}.cs: chip select is for SPI parts; I2C parts have an address")
    else:
        if "cs" not in part:
            out.append(f"{where}: an SPI part needs cs (the chip-select pin, e.g. {example(engine).split('..')[0]})")
        elif parse(part["cs"], engine) is None:
            out.append(f"{where}.cs: {part['cs']!r} is not a pin of a {engine} board ({example(engine)})")
        if "address" in part:
            out.append(f"{where}.address: SPI parts are selected by cs, not by an address")
        if "dc" in spec.get("bus", {}).get("spi", {}) and "dc" not in part:
            out.append(f"{where}: {spec['name']} needs dc (the data/command pin the firmware drives)")
        if "dc" in part and parse(part["dc"], engine) is None:
            out.append(f"{where}.dc: {part['dc']!r} is not a pin of a {engine} board ({example(engine)})")
    return out


def signal_problem(spec: dict) -> str:
    """What the schema has against a signal, in one sentence ("" if nothing): for one that does not come from a scenario file."""
    v = _validator("scenario")
    errors = sorted(v.evolve(schema={"$defs": v.schema["$defs"], "$ref": "#/$defs/signal"}).iter_errors(spec), key=lambda e: len(e.path))
    if not errors:
        return ""
    e = errors[0]
    if e.validator == "anyOf":
        return "a signal needs sine, noise, or a recording with rate_hz"
    return f"signal{''.join('.' + str(p) for p in e.path)}: {e.message}"[:200]


def analog_signal_problems(spec: dict, base: Path, engine: str) -> list:
    """Problems of a signal on an ADC pin (volts)."""
    if engine == "esp-emu":
        return ["esp-emulator takes one voltage at a time, a signal needs the ESP32, S3 or C3 on QEMU or a board on Renode"]
    try:
        lowest, highest = Signal(spec, base).span()
    except (ValueError, OSError) as e:
        return [str(e)]
    return [f"the signal goes from {lowest:g} to {highest:g} V, outside 0..3.6 V"] if lowest < 0 or highest > 3.6 else []


def input_problems(spec: dict, values: dict, where: str, base: Path = Path(".")) -> list:
    out, known = [], spec.get("inputs", {})
    for name, v in values.items():
        if name not in known:
            out.append(f"{where}.{name}: {spec['name']} has no input {name!r} (inputs: {', '.join(known)})")
            continue
        if isinstance(v, dict):      # a signal: a formula or a file
            if known[name].get("type"):
                out.append(f"{where}.{name}: only a number can follow a signal")
                continue
            try:
                lowest, highest = Signal(v, base).span()
            except (ValueError, OSError) as e:
                out.append(f"{where}.{name}: {e}")
                continue
            lo, hi = known[name].get("range", [float("-inf"), float("inf")])
            if lowest < lo or highest > hi:
                out.append(f"{where}.{name}: the signal goes from {lowest:g} to {highest:g}, outside {lo}..{hi} {known[name].get('unit', '')}".rstrip())
            continue
        if known[name].get("type") or isinstance(v, str):
            try:
                input_value(known[name], f"{where}.{name}", v)
            except ValueError as e:
                out.append(str(e))
            continue
        lo, hi = known[name].get("range", [float("-inf"), float("inf")])
        if not lo <= v <= hi:
            unit = known[name].get("unit", "")
            out.append(f"{where}.{name}: {v} is outside {lo}..{hi} {unit}".rstrip())
    return out


def _muxes(parts: list) -> list:
    """Parts behind a TCA9548A: the switch exists on the same bus; an address is used once per channel, and a
    part straight on the bus does not share its address with any other."""
    out, by = [], {p["name"]: p for p in parts}
    seen = {}
    for i, p in enumerate(parts):
        if not on_i2c(p) or "address" not in p:
            continue
        m = p.get("mux")
        if m:
            mux = by.get(m["part"])
            if mux is None or mux.get("model") != "tca9548a":
                out.append(f"board.parts[{i}].mux.part: {m['part']!r} is not a tca9548a part")
                continue
            if hand_bus(mux) != hand_bus(p):
                out.append(f"board.parts[{i}].mux: {m['part']} is on {mux.get('bus')}, this part on {p.get('bus')}")
        key = (hand_bus(p), p["address"])
        where = (m["part"], m["channel"]) if m else None
        for j, other in seen.get(key, []):
            if where is None or other is None or where == other:
                out.append(f"board.parts[{i}].address: {p['address']:#04x} on {p.get('bus')} is already "
                           f"{parts[j]['name']}" + (" on the same channel" if where and where == other else ""))
        seen.setdefault(key, []).append((i, where))
    return out
