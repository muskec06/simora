# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A project's files and the session scenario they need: network, BLE, CAN, Modbus, modem."""
import re
from math import prod
from pathlib import Path

import yaml

from .appboards import BOARDS
from .appparts import is_sam, pin_id
from .numicro import on_i2c


SAFE_PATH = re.compile(r"^(src|include|web)/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")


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


def wants_network(board_id: str, files: dict, parts: list) -> bool:
    """An app that uses vr::net on an ESP board without a W5500: QEMU's Ethernet stands in for Wi-Fi (its driver
    is in every build of these boards: sdkconfig.net), the C5 and C6 join esp-emulator's access point. The session gets the broker."""
    from .check import ETHERNET_MODELS
    app = (files or {}).get("src/app.cpp", "")
    return (BOARDS[board_id]["board"]["engine"] in ("qemu", "esp-emu") and "vr::net::" in app
            and not any(p.get("model") in ETHERNET_MODELS for p in parts))


def access_point(files: dict) -> dict:
    """The access point of a session on the C5 or C6: the name and password the app itself names, else {} (the build's: simora, simora-pass)."""
    app = (files or {}).get("src/app.cpp", "")
    m = re.search(r'net::begin\(\s*\{\s*"([^"]{1,32})"\s*,\s*"([^"]{0,63})"', app)
    if not m and not re.search(r"#\s*ifndef\s+VR_WIFI_SSID", app):
        m = re.search(r'#\s*define\s+VR_WIFI_SSID\s+"([^"]{1,32})".*?#\s*define\s+VR_WIFI_PASSWORD\s+"([^"]{0,63})"', app, re.S)
    return {"ssid": m[1], "password": m[2]} if m else {}


def wants_update(board_id: str, files: dict) -> bool:
    """An app that uses ESP-IDF's OTA on a board of QEMU: the <env>_ota build, with two update slots and the bootloader's way back. esp-emulator
    writes its flash file only when it ends, so the session could not see what an update does there."""
    return BOARDS[board_id]["board"]["engine"] == "qemu" and bool(re.search(r"\besp_(?:https_ota|ota_)", (files or {}).get("src/app.cpp", "")))


def wants_ble(board_id: str, files: dict) -> bool:
    """An app that uses vr::ble on an ESP board: the <env>_ble build (QEMU: NimBLE over UART1 HCI; C5 and C6: the chip's own
    controller calls) and the session's BLE controller model, which the page drives as the phone."""
    return BOARDS[board_id]["board"]["engine"] in ("qemu", "esp-emu") and "vr::ble::" in (files or {}).get("src/app.cpp", "")


# Boards whose CAN controller checks/feature_matrix.py has checked: the TWAI of QEMU (ESP32, S3, C3) and of esp-emulator (C5, C6), Renode's
# STMCAN, Simora's FlexCAN. Others have no CAN controller (F411, F401, G071, C071, nRF52840).
CAN_PLATFORMS = {"stm32:STM32F446RE", "stm32:STM32F103C8", "stm32:STM32L476RG", "stm32:STM32L432KC", "stm32:STM32G474RE", "simora:stm32f767.repl", "simora:stm32h743.repl",
                 "platforms/boards/mimxrt1064_evk.repl"}
# CAN1 (tx, rx) of boards that Verino's can example has no pins.h for: the chip's CAN pins (Verino's AF tables) that are free on the board
CAN_PINS = {"nucleo_l432kc": (12, 11), "nucleo_g474re": (12, 11), "nucleo_f767zi": (49, 48), "nucleo_h743zi": (49, 48)}


# The Modbus slave the workbench puts on the app's RS-485 UART: Verino's modbus example's energy meter
# (input 0 voltage in 0.1 V, input 1 frequency in 0.1 Hz, holding 16 sample period, coil 0 alarm relay).
WORKBENCH_METER = {"unit": 1, "input": {"start": 0, "values": [2301, 500]}, "holding": {"start": 16, "values": [0]},
                   "coils": {"start": 0, "values": [0]}}
WORKBENCH_METER_BAUD = 9600   # what the meter is set to, as the examples and the prompt say


# Workbench board -> the board folder of Verino's can and modbus examples, whose pins.h name the CAN and RS-485
# pins with their source. On the other boards Verino's pin solver picks the serial pins (_solved_bus_pins).
BUS_PIN_BOARDS = {"esp32c3": "esp32c3", "esp32c5": "esp32c5", "esp32c6": "esp32c6", "esp32": "esp32dev", "esp32s3": "esp32s3", "nucleo_f446re": "nucleo_f446re",
                  "nucleo_l476rg": "nucleo_l476rg", "bluepill_f103c8": "bluepill_f103c8", "blackpill": "blackpill_f411ce",
                  "nucleo_g071rb": "nucleo_g071rb", "mimxrt1064_evk": "mimxrt1064_evk"}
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
    if "CAN" in wanted and (why := no_can(board_id)):
        raise ValueError(why)
    root, folder = verino_dir(), BUS_PIN_BOARDS.get(board_id)
    if not folder:
        return _solved_bus_pins(board_id, wanted, taken)
    out, before = [], dict(taken)
    for name in wanted:
        src = root and folder and root / "examples" / BUS_PIN_NAMES[name] / "boards" / folder / "pins.h"
        m = src and src.is_file() and re.search(rf"^constexpr vr::\w+ {BUS_PIN_FROM.get(name, name)}\s*(?:=\s*([^;]+)|\{{([^}}]*)\}});.*$",
                                                 src.read_text(), re.M)
        if not m and "CAN" not in wanted:
            taken.clear()                # this board's example has no such pins: the solver picks all of them
            taken.update(before)
            return _solved_bus_pins(board_id, wanted, taken)
        if not m:
            raise ValueError(f"pins::{name}: the workbench has no {dict(can='CAN', buses='modem UART').get(BUS_PIN_NAMES[name], 'RS-485')} "
                             f"pins for {BOARDS[board_id]['label']}; write them in app.cpp (vr::CanBus / vr::UartBus{{N, tx, rx}})")
        nums = [m.group(1)] if m.group(1) else m.group(2).split(",")[1:]   # a PinId, or a bus's tx and rx
        for e in nums:
            if not re.fullmatch(r"[\d\s*+]+", e):
                raise ValueError(f"pins::{name}: cannot read {e!r} in {src}")
            pid = eval(e)   # digits, * and + only (checked above)
            if pid in taken:
                why = f"pins::{name} needs pin {pid}, which {taken[pid]} uses; move that part"
                if "CAN" in wanted:
                    raise ValueError(why)
                taken.clear()   # the example's pin is in use here: the solver picks others
                taken.update(before)
                try:
                    return _solved_bus_pins(board_id, wanted, taken)
                except ValueError:
                    raise ValueError(why) from None
            taken[pid] = f"pins::{name}"
        line = m.group(0).replace(f" {BUS_PIN_FROM[name]}", f" {name}", 1) if name in BUS_PIN_FROM else m.group(0)
        out.append(line + "   // from Verino's " + BUS_PIN_NAMES[name] + " example" +
                   (f" ({BUS_PIN_FROM[name]})" if name in BUS_PIN_FROM else ""))
    return out


def _can_pins(board_id: str, taken: dict) -> list:
    """pins::CAN on a board without a pins.h of Verino's can example: CAN_PINS, or two free pins on an ESP32 chip (any pin will do)."""
    if why := no_can(board_id):
        raise ValueError(why)
    two = CAN_PINS.get(board_id)
    if two is None:
        from . import hwcatalog
        pins = hwcatalog._pins_module()
        devices = [{"name": f"taken_{p}", "role": "output", "gpio": p} for p in taken] + [{"name": n, "role": "output"} for n in ("tx", "rx")]
        try:
            got = {a.name: a.gpio for a in pins.solve(pins.load_board(BOARDS[board_id]["verino"]), devices, wifi=False)}
        except SystemExit as e:
            raise ValueError(str(e)) from None
        two = (got["tx"], got["rx"])
    for pid in two:
        if pid in taken:
            raise ValueError(f"pins::CAN needs pin {pid}, which {taken[pid]} uses; move that part")
        taken[pid] = "pins::CAN"
    port = 0 if BOARDS[board_id]["board"]["engine"] in ("qemu", "esp-emu") else 1
    return [f"constexpr vr::CanBus CAN{{{port}, {two[0]}, {two[1]}}};   // chosen by Simora"]


def no_can(board_id: str) -> str:
    """Why the board has no CAN on the workbench, "" when it has."""
    b = BOARDS[board_id]["board"]
    if b["engine"] in ("qemu", "esp-emu") or b.get("platform") in CAN_PLATFORMS:
        return ""
    return f"{BOARDS[board_id]['label']} has no CAN here: the chip has no CAN controller"


def _solved_bus_pins(board_id: str, wanted: list, taken: dict) -> list:
    """bus_pins for a board Verino's examples have no pins.h for: its pin solver picks free pins from the board file."""
    from . import hwcatalog
    if "CAN" in wanted:
        return _can_pins(board_id, taken) + (_solved_bus_pins(board_id, rest, taken) if (rest := [n for n in wanted if n != "CAN"]) else [])
    if {"UART_MODEM", "UART_RS485"} <= set(wanted):
        raise ValueError(f"{BOARDS[board_id]['label']}: the workbench wires one serial part here, the modem or RS-485; use one of them")
    pins = hwcatalog._pins_module()
    devices = [{"name": f"taken_{p}", "role": "output", "gpio": p} for p in taken]
    if uart := next((n for n in wanted if n.startswith("UART")), None):
        devices += [{"name": "tx", "role": "uart_tx"}, {"name": "rx", "role": "uart_rx"}]
    if "RS485_DE" in wanted:
        devices.append({"name": "de", "role": "output"})
    board, console = pins.load_board(BOARDS[board_id]["verino"]), re.fullmatch(r"(?:usart|sercom)(\d+)", BOARDS[board_id]["board"].get("uart") or "")
    for i in range(8):
        try:
            got = {a.name: a for a in pins.solve(board, devices, wifi=False)}
        except SystemExit as e:
            raise ValueError(str(e)) from None
        if not (uart and console and str(got["tx"].port) == console[1]):
            break   # else the log's own USART: once more without these pins
        devices[:0] = [{"name": f"console_{i}_{k}", "role": "output", "gpio": got[k].gpio} for k in ("tx", "rx")]
    taken.update({got[k].gpio: f"pins::{uart}" for k in ("tx", "rx") if k in got})
    why = "   // chosen by Verino's pin solver"
    out = [f"constexpr vr::UartBus {uart}{{{got['tx'].port}, {got['tx'].gpio}, {got['rx'].gpio}}};{why}"] if uart else []
    if "de" in got:
        taken[got["de"].gpio] = "pins::RS485_DE"
        out.append(f"constexpr vr::PinId RS485_DE = {got['de'].gpio};{why}")
    return out


def refused_parts(board_id: str, wiring: dict) -> str:
    """Why this board cannot run the wired parts, "" when it can: told as soon as such a part is added, and again at a build."""
    if BOARDS[board_id]["board"]["engine"] != "esp-emu":
        return ""
    fast = [p["name"] for p in wiring["bus"] if "sck" in (p.get("pins") or {})] + \
           [g["name"] for g in wiring["gpio"] if g["type"] == "shift165"]
    return (f"{BOARDS[board_id]['label']}: {', '.join(fast)}: an HX711 or 74HC165 is clocked faster than this board's engine "
            "hands a pin change to a part; use another board for it") if fast else ""


def check_engine(board_id: str, files: dict, wiring: dict):
    """Raises ValueError for what the board cannot run, before the build: a radio on the nRF52840, i.MX RT and M032,
    and on the C5 and C6 the parts that are clocked faster than esp-emulator hands a pin
    change to a part (docs/limits.md)."""
    engine = BOARDS[board_id]["board"]["engine"]
    no_radio = BOARDS[board_id]["env"].startswith(("nrf52", "mimxrt", "numaker", "zero"))
    label, app = BOARDS[board_id]["label"], (files or {}).get("src/app.cpp", "")
    if engine != "esp-emu" and not no_radio:
        return
    from .check import ETHERNET_MODELS
    if no_radio:
        if "vr::ble::" in app:
            raise ValueError(f"{label}: BLE is not simulated on this board; the ESP32 boards have it")
        if "vr::net::" in app and not any(p.get("model") in ETHERNET_MODELS for p in wiring["bus"]):
            raise ValueError(f"{label}: there is no Wi-Fi on this board; add a W5500 or use an ESP32 board")
        return
    if board_id == "esp32c5" and "vr::sleep::light" in app:
        raise ValueError(f"{label}: light sleep is not simulated on this board (its emulator restarts the chip); deep sleep is, or use an ESP32-C6")
    if why := refused_parts(board_id, wiring):
        raise ValueError(why)


def session_pads(board_id: str, parts: list, gpio: list, files: dict) -> dict:
    """The pads of each bus, which esp-emulator finds parts by: I2C from the board, SPI from the wiring, UART1 and
    CAN from the app's vr::UartBus{1, tx, rx} and vr::CanBus{0, tx, rx}."""
    out = {}
    if any(str(p.get("bus") or BOARDS[board_id]["i2c"]).startswith("i2c") for p in parts):
        out[BOARDS[board_id]["i2c"]] = dict(zip(("sda", "scl"), BOARDS[board_id]["i2c_pins"]))
    lines = {role: g["pin"] for g in gpio or [] for role, t in
             (("sck", "_spi_clk"), ("mosi", "_spi_mosi"), ("miso", "_spi_miso")) if g["type"] == t}
    for bus in {p["bus"] for p in parts if str(p.get("bus")).startswith(("spi", "qspi", "usci", "sercom"))}:
        out[bus] = lines
    text = (files or {}).get("src/app.cpp", "") + (files or {}).get("include/pins.h", "")
    if m := re.search(r"UartBus\s*\w*\s*\{\s*1\s*,\s*(\d+)\s*,\s*(\d+)", text):
        out["uart1"] = {"tx": f"GPIO{m.group(1)}", "rx": f"GPIO{m.group(2)}"}
    if "vr::Can " in text and (m := re.search(r"CanBus\s*\w*\s*\{\s*0\s*,\s*(\d+)\s*,\s*(\d+)", text)):
        out["can0"] = {"tx": f"GPIO{m.group(1)}", "rx": f"GPIO{m.group(2)}"}
    return out


def bus_taken(board_id: str, wiring: dict, files: dict) -> dict:
    """PinId -> user of the pins a bus pin must not take: the user's parts, and the I2C pins when an I2C part
    or the app uses I2C. The board's own LEDs and buttons are left out: Verino's examples share them, as a
    real board does."""
    taken = {pin_id(g["pin"], board_id): g["name"] for g in wiring["gpio"] if not g.get("onboard") and g.get("pin")}
    if any(q.get("bus") is None or on_i2c(q) for q in wiring["bus"]) \
            or re.search(r"\bpins::I2C_|\bvr::I2c\b", (files or {}).get("src/app.cpp", "")):
        taken.update({pin_id(p, board_id): "the I2C bus" for p in BOARDS[board_id]["i2c_pins"]})
    return taken


def unit(board_id: str, n: str) -> int | str:
    """A UART as a service of a scenario names it: its number, or sercom<n> on the SAM D21."""
    return f"sercom{int(n)}" if is_sam(board_id) else int(n)


def direction_pin(board: dict, files: dict) -> str:
    """The pin on DE and /RE that the app gives its vr::Rs485, as the scenario names it; "" when the source does not say it plainly."""
    app, header = (files or {}).get("src/app.cpp", ""), (files or {}).get("include/pins.h", "")
    m = re.search(r"\bvr::Rs485\s+\w+\s*[{(]\s*\w+\s*,\s*([\w:*+ ]+?)\s*[})]", app)
    value = m[1] if m else ""
    if name := re.fullmatch(r"(?:pins::)?([A-Za-z_]\w*)", value):
        m = re.search(rf"\b{name[1]}\s*=\s*([\d*+ ]+?)\s*;", header + app)
        value = m[1] if m else ""
    if not re.fullmatch(r"\d+( *[*+] *\d+)*", value):
        return ""
    n = sum(prod(int(f) for f in term.split("*")) for term in value.split("+"))
    if board["engine"] == "qemu":
        return f"GPIO{n}"
    if str(board.get("platform", "")).startswith("samd21:"):
        return f"P{chr(65 + n // 32)}{n % 32}"
    if "imxrt" in str(board.get("platform", "")):
        return f"GPIO{n // 32 + 1}_IO{n % 32:02d}"
    return f"P{n // 32}.{n % 32:02d}" if str(board.get("platform", "")).endswith("nrf52840.repl") else f"P{chr(65 + n // 16)}{n % 16}"


def wants_buses(board_id: str, files: dict) -> dict:
    """Industrial services the app's source asks for: `can` for a vr::Can, `modbus` (the workbench meter on the
    UART of its first vr::UartBus{N, ...}) for a vr::modbus::Master. Raises ValueError on a board without CAN."""
    import re
    app = (files or {}).get("src/app.cpp", "")
    out = {}
    if re.search(r"\bvr::Can\s+\w+", app):
        if why := no_can(board_id):
            raise ValueError(why)
        out["can"] = {}
    if "vr::modbus::Master" in app:
        m = re.search(r"UartBus\s*\{\s*(\d+)", app) or re.search(r"UartBus UART_RS485\{\s*(\d+)", (files or {}).get("include/pins.h", ""))
        if not m:
            raise ValueError("vr::modbus::Master: give its vr::Uart a vr::UartBus{N, tx, rx} in app.cpp, so the "
                             "workbench knows where to put the meter")
        out["modbus"] = {"uart": unit(board_id, m.group(1)), "devices": {"meter": dict(WORKBENCH_METER)}}
        board = BOARDS[board_id]["board"]
        from .check import has_transceiver
        if has_transceiver(board) or str(board.get("platform", "")).startswith(("numicro:", "samd21:")):   # where a byte has its time
            out["modbus"]["baud"] = WORKBENCH_METER_BAUD
            if pin := direction_pin(board, files):
                out["modbus"]["de"] = pin
    if re.search(r"\bQuectel\s+\w+\s*[{(]", app):   # verino-drivers quectel: the workbench's LTE modem on its UART
        m = re.search(r"UART_MODEM\s*\{\s*(\d+)", (files or {}).get("include/pins.h", "")) or \
            (None if "pins::UART_MODEM" in app else re.search(r"UartBus\s*\{\s*(\d+)", app))
        if not m and "pins::UART_MODEM" in app:
            m = re.search(r"UART_GPS\{\s*(\d+)", (bus_pin_source(board_id) or ""))
        if not m:
            raise ValueError("Quectel modem: open its vr::Uart on pins::UART_MODEM (or a vr::UartBus{N, tx, rx}), so the "
                             "workbench knows where to put the modem")
        out["modem"] = dict(WORKBENCH_MODEM, uart=unit(board_id, m.group(1)))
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


def session_file(board_id: str, parts: list, firmware: Path, dest: Path, gpio: list | None = None, **what) -> Path:
    path = dest / "session.yaml"
    path.write_text(yaml.safe_dump(session_spec(board_id, parts, firmware, gpio, **what), sort_keys=False))
    return path


def session_spec(board_id: str, parts: list, firmware: Path | str, gpio: list | None = None, network: bool = False, ble: bool = False,
                 serve: int | None = None, buses: dict | None = None, files: dict | None = None, timing: str | None = None) -> dict:
    b = BOARDS[board_id]
    board = dict(b["board"], name=f"workbench-{board_id}")
    if network:
        board["network"] = "user"
        if board["engine"] == "esp-emu" and (wifi := access_point(files)):
            board["wifi"] = wifi
    board["parts"] = [{k: v for k, v in dict(p, bus=p.get("bus") or b["i2c"]).items() if k != "module" and (k, v) != ("address", None)} for p in parts]
    if board["engine"] == "esp-emu" and (pads := session_pads(board_id, board["parts"], gpio, files)):
        board["buses"] = pads
    if gpio:
        board["gpio_parts"] = [{k: g[k] for k in ("name", "type", "pin", "pins", "params", "via") if k in g} for g in gpio
                               if not g["type"].startswith("_")]
    if timing:
        board["timing"] = timing
    spec = {"board": board, "firmware": str(firmware), "live": True}
    from .check import ETHERNET_MODELS
    if network or "modem" in (buses or {}) or any(p.get("model") in ETHERNET_MODELS for p in parts):   # broker, HTTP stub
        spec["services"] = {"mqtt": {}, "http": {"routes": []}}   # the page sets the stub's answers
    if ble:
        spec.setdefault("services", {})["ble"] = {}
    if any(p.get("model") == "sx1262" for p in parts):   # the other end of the link: the driver's own settings
        spec.setdefault("services", {})["lora"] = {}
    for name, svc in (buses or {}).items():   # can, modbus: the page plays the other nodes
        spec.setdefault("services", {})[name] = svc
    if serve and (network or any(p.get("model") in ETHERNET_MODELS for p in parts)):
        board["serve"] = [serve]
    return spec
