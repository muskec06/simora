# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora init`: from a project folder (PlatformIO, ESP-IDF, CubeMX) or an ELF file to a scenario that runs, with a twin that must fail (phase 31/03).
The chip comes from the project's own files, the console and the expected line from a short run of the firmware. No file is ever overwritten."""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import textwrap
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import numicro, samd21
from .elfsym import RADIO, radio_note, symbols
from .engines.renode import EngineError
from .model import at_address
from .runexpect import SCANNED
from .stm32gen import HAND_CHIPS, crystal_hz, load, usb_unit
from .stm32gen import chips as generated

ENOUGH = 20   # restarts of the chip after which it need not look on: each costs Renode 50 ms of computer time
AFTER = 2.0   # and how long it looks on after that line, for an abort, a restart, an endless loop, an I2C address without a part
USB_CONSOLE = ("esp32c3", "esp32s3", "esp32c5", "esp32c6")   # engines.qemu, engines.espemu: board.uart: usb
LONGEST = 10.0   # virtual seconds that the short run waits for the app's first line
QEMU, ESP_EMU = ("esp32", "esp32s3", "esp32c3"), ("esp32c5", "esp32c6")
COUSINS = {"esp32s2": "esp32s3", "esp32s31": "esp32s3", "esp32p4": "esp32s3", "esp32c2": "esp32c3", "esp8684": "esp32c3", "esp32c61": "esp32c6", "esp32h2": "esp32c6"}   # the nearest by core and SDK
MACHINES = {40: "Arm", 94: "Xtensa", 243: "RISC-V"}   # e_machine of an ELF file
ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAMP = re.compile(r"^(?:[EWIDV] \(\d+\) |[EWIDV] \([\d:. -]+\) |\[[\d:.,]+\] )")   # the time in front of a line of ESP-IDF's or Zephyr's log
# Lines of the ROM, the second-stage bootloader and the system's start, which every firmware prints.
ROM = re.compile(r"^(ets \w|ESP-ROM:|Build:|rst:0x|configsip:|clk_drv:|mode:|load:0x|t?ho \d+ tail|entry 0x|SPIWP:|SPI mode:|Saved PC:|Chip Revision|\*\*\* Booting |\s*$)")
SYSTEM = {"boot", "boot.esp32", "boot.esp32s3", "boot.esp32c3", "boot.esp32c5", "boot.esp32c6", "bootloader_flash", "esp_image", "cpu_start", "app_init", "app_start", "efuse_init", "heap_init",
          "spi_flash", "sleep", "sleep_gpio", "sleep_clock", "main_task", "octal_psram", "quad_psram", "esp_psram", "MSPI DQS", "MSPI Timing", "cpu", "app_cpu", "pro_cpu", "coexist", "rtc", "flash_init", "pmu_init", "psram_mspi", "rtcinit", "phy_init", "phy", "BLE_INIT", "wifi", "wifi_init", "net80211", "pp",
          "sleep_sys_periph", "MSPI Timing Tuning", "opi psram", "psram", "clk", "intr_alloc", "esp_core_dump_flash"}


class Stop(Exception):
    """The command cannot go on; the text says why and what to do."""


def known() -> list:
    return sorted([*generated(), *HAND_CHIPS.values()]) + ["nRF52840", "MIMXRT1064", "M032SE3AE", "ATSAMD21G18A"] + [c.upper().replace("ESP32", "ESP32-", 1).rstrip("-") for c in QEMU + ESP_EMU]


def nearest(mcu: str) -> str:
    """The chip that Simora has with the most of the name in common, of the same family; "" when there is none."""
    m = re.sub(r"[^a-z0-9]", "", mcu.lower())
    if m.startswith(("esp32", "esp8684")):
        return COUSINS.get(m, "")
    if m.startswith("nrf52"):
        return "nRF52840"
    if m.startswith("mimxrt10"):
        return "MIMXRT1064"
    if m.removeprefix("numaker").startswith(("m031", "m032")):
        return "M032SE3AE"
    if re.match(r"(at)?sam(d[012]|l2|c2|r2|da1)", m):   # Microchip's other Cortex-M0+ parts with the same SERCOM units
        return "ATSAMD21G18A"
    same = lambda c: len(os.path.commonprefix([c.lower(), m]))   # noqa: E731
    best = max(sorted([*generated(), *HAND_CHIPS.values()]), key=lambda c: (same(c), c[-1].lower() == m[10:11]))
    return best if same(best) >= 7 else ""   # STM32F4: the family


def board_of(mcu: str) -> dict:
    """The board keys of a chip by its name in PlatformIO's board files, a .ioc or --board (esp32c3, stm32f411ceu6, nrf52840_xxaa); {} when Simora lacks it."""
    m = re.sub(r"[^a-z0-9]", "", mcu.lower())
    if m in QEMU:
        return {"engine": "qemu", "machine": m}
    if m in ESP_EMU:
        return {"engine": "esp-emu", "machine": m}
    if m.startswith("nrf52840"):
        return {"engine": "renode", "platform": "platforms/cpus/nrf52840.repl"}
    if m.startswith("mimxrt1064"):
        return {"engine": "renode", "platform": "platforms/boards/mimxrt1064_evk.repl"}
    if chip := numicro.chip_of(mcu):
        return {"engine": "renode", "platform": f"numicro:{chip}"}
    if chip := samd21.chip_of(mcu):
        return {"engine": "renode", "platform": f"samd21:{chip}"}
    chip = m[:11].upper()
    if chip in generated():
        return {"engine": "renode", "platform": f"stm32:{chip}"}
    hand = {c: f for f, c in HAND_CHIPS.items()}
    return {"engine": "renode", "platform": f"simora:{hand[chip]}"} if chip in hand else {}


def consoles(board: dict) -> list:
    """The UARTs a console can be on, the usual one first."""
    p = board["platform"]
    if p.endswith("nrf52840.repl"):
        return ["uart0", "uart1"]
    if "imxrt" in p:
        return ["lpuart1", *(f"lpuart{n}" for n in range(2, 9))]
    if numicro.is_numicro(p):
        chip = numicro.part(p[8:])
        return [u for u in (*(f"uart{n}" for n in range(8)), "usci0", "usci1") if not numicro.lacks(chip, u)]
    if samd21.is_samd21(p):   # Arduino Zero: Serial is SERCOM5, Serial1 SERCOM0
        chip = samd21.part(p[7:])
        return [u for u in ("sercom5", "sercom0", "sercom1", "sercom2", "sercom3", "sercom4") if not samd21.lacks(chip, u)]
    chip = p[6:] if p.startswith("stm32:") else HAND_CHIPS[p[7:]]
    units = [u["name"].lower() for u in load(chip)["peripherals"] if u.get("kind") == "usart"]
    first = "usart3" if chip in HAND_CHIPS.values() else "usart2" if chip[9] == "R" else "usart1"   # a Nucleo-144's, a Nucleo-64's, else
    return sorted(units, key=lambda u: (u != first, u)) + (["usb"] if p.startswith("stm32:") and usb_unit(chip) else [])


# ---- the project ----

def command() -> str:
    """How this Simora is called: `simora` when it was installed (scripts/wheel.sh)."""
    return "simora" if shutil.which("simora") or (Path(sys.executable).parent / "simora").is_file() else "python -m simora"


def _pio() -> str:
    from .install import platformio
    if exe := platformio():
        return exe
    raise Stop("this is a PlatformIO project and `pio` is not found: pip install platformio, or give the ELF file with --board")


def _board_file(root: Path, board: str) -> dict:
    core = Path(os.environ.get("PLATFORMIO_CORE_DIR") or Path.home() / ".platformio")
    linked = []   # platform = symlink://<folder>
    for f in sorted((core / "platforms").glob("*.pio-link")):
        try:
            link = json.loads(f.read_text())
            linked.append(Path(link["cwd"], link["spec"]["uri"].partition("://")[2]) / "boards" / f"{board}.json")
        except (KeyError, TypeError, ValueError):
            pass
    for f in (root / "boards" / f"{board}.json", core / "boards" / f"{board}.json", *sorted((core / "platforms").glob(f"*/boards/{board}.json")), *linked):
        if f.exists():
            return json.loads(f.read_text())
    return {}


def _text(v) -> str:
    return " ".join(map(str, v)) if isinstance(v, list) else str(v or "")


def _pio_error(text: str) -> str:
    """PlatformIO's own message: of a crash the line before its long advice on where to report it."""
    return text.partition("\n====")[0].strip()[-300:].rpartition("\n")[2] if "\n====" in text else text.strip()[-300:]


def _hse(flags: str) -> int | None:
    m = re.search(r"-D\s*HSE_VALUE=\S*?(\d{7,8})(?!\d)", flags)
    return int(m.group(1)) if m else None


def platformio(root: Path, env: str | None, override: str | None, say, writes: bool = True) -> dict:
    pio = _pio()
    r = subprocess.run([pio, "project", "config", "--json-output", "-d", str(root)], capture_output=True, text=True)
    if r.returncode:
        raise Stop(f"PlatformIO cannot read platformio.ini: {_pio_error(r.stderr or r.stdout)}")
    conf = {name: dict(options) for name, options in json.loads(r.stdout)}
    envs = [n[4:] for n in conf if n.startswith("env:")]
    top = conf.get("platformio", {})
    if env and env not in envs:
        raise Stop(f"platformio.ini has no environment {env}; it has {', '.join(envs) or 'none'}")
    if not envs:
        raise Stop("platformio.ini has no environment")
    chosen = env or (top.get("default_envs") or envs)[0]
    o = conf[f"env:{chosen}"]
    board = o.get("board", "")
    build = Path(os.environ.get("PLATFORMIO_BUILD_DIR") or top.get("build_dir") or ".pio/build")
    folder = (build if build.is_absolute() else root / build) / chosen
    data = _board_file(root, board)
    mcu = override or o.get("board_build.mcu") or data.get("build", {}).get("mcu", "")
    if mcu:   # before a build that may take minutes
        chip_board(mcu, f"board {board} ({mcu})" if not override else mcu)
    if writes:
        _free(root, env)
    elf = _newest(folder)
    if not elf or _changed(root, elf):
        say(f"building {chosen}: pio run -e {chosen}")
        from .install import pio_env
        r = subprocess.run([pio, "run", "-d", str(root), "-e", chosen], capture_output=True, text=True, env=pio_env())
        if r.returncode:
            raise Stop(f"the build failed; the end of its output:\n{(r.stdout + r.stderr).strip()[-1500:]}")
        elf = _newest(folder)
        data = data or _board_file(root, board)
        mcu = mcu or data.get("build", {}).get("mcu", "")
    if not elf:
        raise Stop(f"no ELF file in {folder} after the build")
    if not mcu:
        raise Stop(f"PlatformIO's board file of {board or 'this environment'} is not found: name the chip with --board (e.g. --board STM32F411CE)")
    b = data.get("build", {})
    flags = _text(o.get("build_flags")) + " " + _text(b.get("extra_flags"))
    memory = _text(o.get("board_build.arduino.memory_type") or b.get("arduino", {}).get("memory_type") if isinstance(b.get("arduino"), dict) else "")
    sdk = next((f for f in (root / f"sdkconfig.{chosen}", root / "sdkconfig") if f.exists()), None) if "espidf" in _text(o.get("framework")) else None
    return {"kind": "PlatformIO", "root": root, "name": f"{root.name}-{chosen}", "mcu": mcu, "what": f"environment {chosen}" + (f", board {board}" if board else ""), "elf": elf, "hse": _hse(_text(o.get("build_flags"))),
            "psram": ("oct" if memory.endswith("opi") else "quad") if "BOARD_HAS_PSRAM" in flags else _psram(sdk), "build": f"pio run -e {chosen}", "env": chosen, "pio_board": board,
            "others": [e for e in envs if e != chosen] if not env else []}


def _changed(root: Path, elf: Path) -> bool:
    """The project's own files are newer than the build."""
    files = [root / "platformio.ini", *(f for d in ("src", "include", "lib", "boards") for f in (root / d).rglob("*") if f.is_file())]
    return any(f.exists() and f.stat().st_mtime > elf.stat().st_mtime for f in files)


def _free(root: Path, env: str | None) -> tuple:
    """The two files to write, before anything slow; Stop when one is there."""
    stem = f"scenario-{env}" if env else "scenario"
    both = root / "sim" / f"{stem}.yaml", root / "sim" / f"{stem}-fail.yaml"
    for f in both:
        if f.exists():
            raise Stop(f"{_short(f)} is there already and stays as it is; move it away for a new one, or run it: {command()} run {_short(f)}")
    return both


def _psram(sdkconfig: Path | None) -> str:
    text = sdkconfig.read_text(errors="replace") if sdkconfig and sdkconfig.exists() else ""
    return "" if not re.search(r"(?m)^CONFIG_SPIRAM=y", text) else "oct" if re.search(r"(?m)^CONFIG_SPIRAM_MODE_OCT=y", text) else "quad"


def _newest(*folders) -> Path | None:
    elfs = [f for d in folders if d.is_dir() for f in d.glob("*.elf")]
    return max(elfs, key=lambda f: (f.name == "firmware.elf", f.stat().st_mtime), default=None)


def esp_idf(root: Path, build: Path, override: str | None) -> dict:
    d = json.loads((build / "project_description.json").read_text())
    return {"kind": "ESP-IDF", "root": root, "name": d.get("project_name") or root.name, "mcu": override or d["target"], "what": f"target {d['target']}", "elf": build / d["app_elf"], "hse": None,
            "psram": _psram(Path(d.get("config_file") or root / "sdkconfig") if Path(d.get("config_file") or "/nowhere").exists() else root / "sdkconfig"), "build": "idf.py build"}


def cubemx(root: Path, ioc: Path, elf: Path | None, override: str | None) -> dict:
    keys = dict(line.split("=", 1) for line in ioc.read_text(errors="replace").splitlines() if "=" in line)
    folders = [root / d for d in ("Debug", "Release", "build", "build/Debug", "build/Release", "cmake-build-debug")]
    if not (elf := elf or _newest(*folders)):
        raise Stop(f"no ELF file in {', '.join(str(f.relative_to(root)) for f in folders)}: build the project first, or give the ELF file itself")
    mcu = override or keys.get("Mcu.CPN") or keys.get("Mcu.UserName") or keys.get("Mcu.Name", "")
    hse = keys.get("RCC.HSE_VALUE", "")
    return {"kind": "CubeMX", "root": root, "name": root.name, "mcu": mcu, "what": f"{ioc.name}, {mcu}", "elf": elf, "hse": int(hse) if hse.isdigit() else None, "psram": "", "build": "your usual build",
            "uarts": [u.lower() for k, u in keys.items() if re.fullmatch(r"Mcu\.IP\d+", k) and re.fullmatch(r"(LP)?US?ART\d", u)]}


def chip_board(mcu: str, what: str) -> dict:
    board = board_of(mcu)
    if not board:
        near = nearest(mcu)
        raise Stop(f"{what}: Simora does not have this chip. " + (f"The nearest that it has is {near}; to try the firmware on it: --board {near}" if near else f"It has none like it; it has {', '.join(known())}"))
    return board


def find(path: Path, env: str | None, board: str | None, say, writes: bool = True) -> dict:
    """What there is to run: the project, its ELF file and chip. A PlatformIO project is built first when it has to be. writes: for `simora init`,
    whose files must not be there yet."""
    path = path.resolve()
    if not path.exists():
        raise Stop(f"{path} does not exist")
    given = path if path.is_file() else None
    if not given and (path / "platformio.ini").exists():
        return platformio(path, env, board, say, writes)
    if env:
        raise Stop(f"--env is for PlatformIO projects; {path} has no platformio.ini")
    if given:   # an ELF file: its project may lie around it
        with open(given, "rb") as f:
            if f.read(4) != b"\x7fELF":
                raise Stop(f"{given} is not an ELF file (a .bin or .hex does not say enough: give the .elf that the build leaves)")
        for root in list(given.parents)[:4]:
            if (given.parent / "project_description.json").exists() and (root / "CMakeLists.txt").exists() and root != given.parent:
                return dict(esp_idf(root, given.parent, board), elf=given)
            if ioc := next(iter(sorted(root.glob("*.ioc"))), None):
                return cubemx(root, ioc, given, board)
        if not board:
            raise Stop("an ELF file does not say its chip: name it with --board, one of " + ", ".join(known()))
        at = given.parent
        while at.name.lower() in ("build", "debug", "release") and at.parent != at:
            at = at.parent
        return {"kind": "ELF file", "root": at, "name": given.stem, "mcu": board, "what": board, "elf": given, "hse": None, "psram": "", "build": "your usual build"}
    if (path / "build" / "project_description.json").exists():
        return esp_idf(path, path / "build", board)
    if ioc := next(iter(sorted(path.glob("*.ioc"))), None):
        return cubemx(path, ioc, None, board)
    if (path / "CMakeLists.txt").exists() and "project.cmake" in (path / "CMakeLists.txt").read_text(errors="replace"):
        raise Stop("an ESP-IDF project without a build folder: run `idf.py build` first")
    elfs = sorted(path.glob("*.elf"))
    if len(elfs) == 1:
        return find(elfs[0], None, board, say)
    raise Stop(f"{path} has no platformio.ini, no ESP-IDF build and no .ioc" + (f", and {len(elfs)} ELF files: name one of them" if elfs else "; give the ELF file with --board"))


# ---- the short run ----

def own_lines(lines: list, last: bool = False) -> tuple:
    """(index of the first line that the app itself prints, index of the last line of the system before it), None for what there is not.
    ESP-IDF's log says when the app begins; `last`: no more lines come, so a log without that line is judged by its tags."""
    app, system, start = None, None, 0
    if any(re.search(r"\b(boot|cpu_start): ", t) for t in lines):
        start = next((i + 1 for i, t in enumerate(lines) if "Calling app_main()" in t), None if not last else 0)
        if start is None:
            return None, None
        system = start - 1 if start else None
    for i, raw in enumerate(lines[start:], start):
        text = ANSI.sub("", raw).rstrip()
        if ROM.match(text):
            system = i if text.strip() else system
            continue
        if (m := STAMP.match(text)) and ":" in text[m.end():] and text[m.end():].split(":", 1)[0].strip() in SYSTEM:
            system = i
            continue
        if "\ufffd" in text or not re.search(r"[A-Za-z0-9]{2}", text):   # noise of another baud rate, a ruler of dashes
            continue
        app = i
        break
    return app, system


def pattern(raw: str) -> str:
    """The expected text as a regular expression: without the time in front and the colours."""
    text = STAMP.sub("", ANSI.sub("", raw).strip())
    return re.escape(text).replace("\\ ", " ").replace("\\-", "-").replace("\\#", "#").replace("\\&", "&").replace("\\~", "~") + (r"\b" if re.search(r"\w$", text) else "")


def quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def scenario_text(p: dict, board: dict, elf: str, steps: str, head: str) -> str:
    keys = "".join(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}\n" for k, v in board.items())
    return f"{head}board:\n{keys}firmware: {elf}\ntimeout: {int(LONGEST) + 5}s\nsteps:\n{steps}"


def listen(p: dict, board: dict, work: Path, scan=None) -> dict:
    """`_listen` on the console of the board; when the app says nothing there, also on the USB serial unit of a chip that has one (`uart` is "usb" then)."""
    told = stop = None
    try:
        told = _listen(p, board, work, scan)
    except Stop as e:
        stop = e
    if (told is None or told["system"]) and board.get("machine") in USB_CONSOLE and "uart" not in board:
        try:
            over = _listen(p, {**board, "uart": "usb"}, work / "usb", scan)
            if not over["system"]:
                return {**over, "uart": "usb"}
        except Stop:
            pass
    if stop:
        raise stop
    return told


def _listen(p: dict, board: dict, work: Path, scan=None) -> dict:
    """Runs the firmware until its app prints a line: {"line", "at_s", "uart" (Renode), "system": the line is the system's own}. scan: a pinscan.Scan, which looks at
    the pins after that."""
    from .pinscan import restarts
    from .runner import Run
    work.mkdir(parents=True, exist_ok=True)
    units = consoles(board) if board["engine"] == "renode" else []
    units.sort(key=lambda u: u not in p.get("uarts", []))   # CubeMX says which it set up
    f = work / "listen.yaml"
    f.write_text(scenario_text(p, {**board, **({"uart": units[0]} if units else {})}, str(p["elf"]), "  - expect: {uart: never}\n", ""))
    r = Run(f, work / "listen")
    heard = {}   # unit -> (file, lines, time of each)
    told = {}    # the answer; what comes after the line is added at the end
    try:
        r.start()
        if scan:
            scan.before(r.engine)
        for u in units[1:]:
            try:
                r.engine.cmd(f"sysbus.{u} CreateFileBackend @{r.out / f'{u}.log'} true")
                heard[u] = []
            except EngineError:
                pass   # not in this platform
        while r.vt < LONGEST:
            r.advance(0.05)
            found = []
            for u in [units[0] if units else "", *heard]:
                if u in heard:
                    log = r.out / f"{u}.log"
                    lines = log.read_bytes().rpartition(b"\n")[0].decode(errors="replace").splitlines() if log.exists() else []
                    heard[u] += [(round(r.vt, 3), t) for t in lines[len(heard[u]):]]
                got = heard[u] if u in heard else r.uart
                app, _ = own_lines([t for _, t in got])
                if app is not None:
                    found.append((got[app][0], u, got[app][1]))
            if found:
                at, u, line = min(found, key=lambda x: x[0])
                told.update(line=line, at_s=at, uart=u, system=False)
                return told
        for u in [units[0] if units else "", *heard]:
            got = heard[u] if u in heard else r.uart
            app, system = own_lines([t for _, t in got], last=True)
            if app is not None:
                told.update(line=got[app][1], at_s=got[app][0], uart=u, system=False)
                return told
            if system is not None:
                told.update(line=got[system][1], at_s=got[system][0], uart=u, system=True)
                return told
        faults = [f"{bus} {what}" for bus, what in r.engine.setup_faults()] if hasattr(r.engine, "setup_faults") else []
        raise Stop(f"the firmware printed no line in {LONGEST:g} s" + (f" on {', '.join([units[0], *heard])}" if units else " on UART0") + ". A console over USB (but for the ESP32-C3, S3, C5 and C6, and the STM32 without the F7 and H7), RTT or semihosting is not heard; "
                   "a firmware without any console can still be checked by its pins (docs/init.md)" + (f". Chip setup: {'; '.join(faults)}" if faults else "") + "".join(f". {x[0].upper()}{x[1:]}" for x in [*stopped(r, []), *r.unanswered()]))
    finally:
        try:
            if scan and hasattr(r, "engine"):
                scan.finish(r)
            if told:
                while r.vt < told["at_s"] + AFTER and restarts(r) < ENOUGH:
                    r.advance(0.05)
                if scan and scan.found and not restarts(r):
                    scan.add(scan.after(r.engine))   # what the firmware sets up late, such as a PWM pin after its sensors
                log = r.out / f"{told['uart']}.log"
                more = log.read_bytes().decode(errors="replace").splitlines() if told["uart"] in heard and log.exists() else []
                told.update(stopped=stopped(r, more), asked=r.engine.i2c_nobody() if hasattr(r.engine, "i2c_nobody") else {}, sent=r.engine.spi_nobody() if hasattr(r.engine, "spi_nobody") else {})
        except EngineError as e:
            scan.why = str(e)
        r.engine.close() if hasattr(r, "engine") else None
        for s in [*r.parts.values(), *r.spi_buses.values(), *r.services.values()]:
            s.close()


def stopped(r, more: list) -> list:
    """What stopped the firmware by itself: a line that says so, restarts, an endless loop with interrupts off. more: lines of another UART than the scenario's."""
    from .stress import PANIC
    lines = [ANSI.sub("", t).strip() for t in [*(t for _, t in r.uart), *more]]
    out = []
    if why := next((t for t in lines if PANIC.search(t) or "ESP_ERROR_CHECK failed" in t), None):
        out.append(f"the firmware stopped itself: {why}")
    times = r.engine.resets() if hasattr(r.engine, "resets") else sum(t.startswith("rst:0x") for t in lines) - 1
    if times > 0:
        out.append(f"the chip started again by itself, {times} time{'s' * (times > 1)} in {r.vt:.2g} s")
    if hasattr(r.engine, "standstill") and (at := r.engine.standstill()):
        out.append(f"the firmware stands still in {at}, an endless loop that it does not leave")
    return out


def missing(asked: dict, elf: Path, sent: dict | None = None) -> tuple:
    """(what to tell, the comment with a line for the scenario) about the I2C addresses that nobody answered and the SPI bytes that no part got."""
    from .hwcatalog import model_buses
    from .runexpect import missing_select
    say, parts, known = [], [], elf.read_bytes().lower()
    for bus, addresses in asked.items():
        if len(addresses) > SCANNED:
            say.append(f"the firmware asked {len(addresses)} addresses on {bus} and nobody answered, as a bus scan does; add the parts that your board has")
            continue
        for a in addresses:
            names = sorted(at_address(a), key=lambda n: n.encode() not in known)   # a part whose name is in the firmware first
            if names:
                name = names[0] + (f"_{a:02x}" if any(x.startswith(f"{{name: {names[0]},") for x in parts) else "")
                parts.append(f"{{name: {name}, model: {names[0]}, bus: {bus}, address: 0x{a:02X}}}")
            rest = ", ".join(names[:12]) + (" and others" if len(names) > 12 else "")
            say.append(f"the firmware asked 0x{a:02X} on {bus} and nobody answered; " + (f"Simora's parts with this address: {rest}" if names else "no part of Simora has this address"))
    models = sorted((n for n, buses in model_buses().items() if "spi" in buses), key=lambda n: n.encode() not in known)
    for bus, (_, pins) in (sent or {}).items():
        cs = missing_select(pins, set())
        say.append(f"the firmware sends on {bus}" + (f" with {cs} low" if cs else "") + f" and no part is there; Simora's SPI parts: {', '.join(models[:12])} and others")
        if cs:
            name = models[0] + ("_" + bus if any(x.startswith(f"{{name: {models[0]},") for x in parts) else "")
            parts.append(f"{{name: {name}, model: {models[0]}, bus: {bus}, cs: {cs}}}")
    text = "".join(textwrap.fill(x[0].upper() + x[1:] + ".", 130, initial_indent="# ", subsequent_indent="#   ") + "\n" for x in say)
    return say, text + (f"# Your part{'s' * (len(parts) > 1)}, under board (choose the model that your board has):\n#   parts: [{', '.join(parts)}]\n" if parts else "")


def _arch(elf: Path, board: dict):
    with open(elf, "rb") as f:
        head = f.read(20)
    got = struct.unpack_from("<H", head, 18)[0]
    want = 40 if board["engine"] == "renode" else 94 if board["machine"] in ("esp32", "esp32s3") else 243
    if got != want:
        raise Stop(f"{elf.name} is for {MACHINES.get(got, f'machine {got}')}, the chip is {MACHINES[want]}")


def board_keys(p: dict) -> tuple:
    """(the scenario's board for a project of `find`, without its console; what to tell about it)."""
    keys, notes = chip_board(p["mcu"], p["what"]), []
    b = {"name": re.sub(r"[^\w.-]+", "-", p["name"]).strip("-").lower() or "own", **keys}
    if keys["engine"] == "qemu" and radio_note(p["elf"], "qemu"):
        b["engine"] = "esp-emu"
        notes.append("The firmware has a radio, so esp-emulator runs it. Its access point is simora / simora-pass; another: board.wifi (docs/network.md)")
    elif keys["engine"] == "qemu" and p["psram"] and keys["machine"] != "esp32c3":
        b["psram_mb"] = 8 if p["psram"] == "oct" else 4 if keys["machine"] == "esp32" else 2
        if p["psram"] == "oct":
            b["psram_octal"] = True
        notes.append(f"The project uses PSRAM; {b['psram_mb']} MB is a guess, the usual module's")
    if b["engine"] == "esp-emu" and symbols(p["elf"], RADIO):
        b["network"] = "user"
    if keys.get("platform", "").startswith(("stm32:", "simora:")) and p["hse"] and p["hse"] != crystal_hz(p["mcu"][:11].upper()):
        b["hse_hz"] = p["hse"]
    return b, notes


def set_up(pins: dict, buses: dict, found: dict, part: bool = True) -> str:
    """The comment on what the firmware has set up (pinscan.py), with a part for its first I2C bus (part: none is named elsewhere)."""
    if not pins:
        return ""
    text = textwrap.fill("Pins that the firmware set up: " + "; ".join(f"{k} {v}" for k, v in pins.items()), 130, initial_indent="# ", subsequent_indent="#   ")
    return text + "\n" + "".join(f"# A sensor on its I2C bus, under board:   parts: [{{name: air, model: bme280, bus: {k}, address: 0x76}}]   with your part, and the address that your firmware uses\n" for k in list(buses)[:1 if part else 0]) + _hand_hint(pins, found)


def wired(seen: dict, buses: dict, asked: dict, elf: Path, sent: dict | None = None) -> tuple:
    """(what to tell, the comment) about pins and parts. seen: Scan.found; asked: a unit that asked for an address is set up, even if the
    look at the pins missed it, as it can in a chip that starts again and again."""
    say, part = missing(asked, elf, sent)
    return say, set_up(seen.get("pins", {}), buses, {**seen.get("buses", {}), **asked, **(sent or {})}, "parts:" not in part) + part


def _hand_hint(pins: dict, found: dict) -> str:
    """No unit of a bus is set up, but pins as software SPI needs them: at least a clock and a select out, one in; or as software I2C does."""
    from .pinscan import hand_i2c
    out, back = [k for k, v in pins.items() if v.startswith("output")], [k for k, v in pins.items() if v.startswith("input")]
    if not found and (wires := hand_i2c(pins, found)):
        return ("# No I2C or SPI unit is set up. If the firmware drives an I2C bus by hand (software I2C), under board, with your part and pins:\n"
                f"#   parts: [{{name: air, model: bme280, bus: i2c, address: 0x76, pins: {{sda: {wires[0]}, scl: {wires[1]}}}}}]\n")
    if found or len(out) < 2 or not back:
        return ""
    return ("# No I2C or SPI unit is set up. If the firmware drives an SPI part by hand (software SPI), under board, with your part and pins:\n"
            f"#   parts: [{{name: oven, model: max31855, bus: spi, cs: {out[0]}, pins: {{sck: {out[1]}, miso: {back[0]}}}}}]\n")


PIO_LINK = '''# Written by `simora init`: `pio run -t simulate` builds the project and runs sim/ in Simora, each twin too. In platformio.ini, for every environment that has a scenario:
#   extra_scripts = post:sim/simora_pio.py
# It looks for Simora where `simora init` last ran on this computer (pio.json in Simora's cache folder), or in $SIMORA_ROOT.
import importlib.util
import json
import os
import sys
from pathlib import Path

Import("env")  # noqa: F821

known = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "simora" / "pio.json"
home = json.loads(known.read_text(encoding="utf-8")) if known.exists() else {}
if os.environ.get("SIMORA_ROOT"):
    home = {"python": os.environ.get("SIMORA_PYTHON") or sys.executable, "root": os.environ["SIMORA_ROOT"]}
target = Path(home.get("root", "")) / "simora" / "pio" / "simulate.py"
if home and target.exists():
    spec = importlib.util.spec_from_file_location("simora_simulate", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.add_to(env, home)  # noqa: F821
else:
    env.AddCustomTarget("simulate", None, "@echo Simora is not known on this computer: run simora init in any project once, or set SIMORA_ROOT && exit 1", title="Simulate")  # noqa: F821
'''


def pio_link(root: Path) -> str:
    """Lets the project's PlatformIO find Simora: sim/simora_pio.py (never over a file that is there), and where Simora is on this computer. The line to tell the user."""
    from .pio.simulate import ENGINES
    known = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "simora" / "pio.json"
    known.parent.mkdir(parents=True, exist_ok=True)
    known.write_text(json.dumps({"python": sys.executable, "root": str(Path(__file__).resolve().parents[1]), "engines": {k: os.environ[k] for k in ENGINES if os.environ.get(k)}}, indent=1), encoding="utf-8")
    link = root / "sim" / "simora_pio.py"
    if not link.exists():
        link.write_text(PIO_LINK, encoding="utf-8")
    ini = (root / "platformio.ini").read_text(encoding="utf-8", errors="replace")
    return "" if "simora_pio.py" in ini else "to run it from PlatformIO (`pio run -t simulate`, or its task list), add to the environment in platformio.ini:  extra_scripts = post:sim/simora_pio.py"


def init(path: Path, env: str | None = None, board: str | None = None, say=print) -> int:
    """Writes sim/scenario.yaml and its twin into the project, runs both; the exit code: 0 when they do what they must."""
    from .pinscan import Scan
    from .runner import run
    p = find(path, env, board, say)
    keys = chip_board(p["mcu"], p["what"])
    _arch(p["elf"], keys)
    good, bad = _free(p["root"], env)
    sim = good.parent
    say(f"{p['kind']} project {p['root'].name}: {p['what']}")
    if p.get("others"):
        say(f"other environments (--env): {', '.join(p['others'])}")
    b, notes = board_keys(p)
    say("running the firmware to see what it prints ...")
    work = sim / ".simora" / "init"
    scan = Scan(b)
    got = listen(p, b, work, scan)
    pins, buses = (scan.found or {}).get("pins", {}), {k: v for k, v in (scan.found or {}).get("buses", {}).items() if "sda" in v}
    if got["uart"]:
        b["uart"] = got["uart"]
    pads = {k: v for k, v in (scan.found or {}).get("buses", {}).items() if k in buses or "sck" in v}
    if b["engine"] == "esp-emu" and pads:   # it wires parts by the pads of their bus, and tells unanswered addresses and SPI bytes without a part only then
        b["buses"] = "{" + ", ".join(f"{k}: {{{', '.join(f'{line}: {pin}' for line, pin in v.items() if line != 'cs')}}}" for k, v in pads.items()) + "}"
        got = listen(p, b, work)
    text = pattern(got["line"])
    shown = STAMP.sub("", ANSI.sub("", got["line"]).strip())
    say(f"at {round(got['at_s'], 3):g} s" + (f" on {got['uart']}" if got["uart"] else "") + f": {shown}")
    if got["system"]:
        notes.append(f"The app itself printed nothing in {LONGEST:g} s; the expected line is the system's own")
    within = max(1, int(got["at_s"] * 2 + 0.999))
    elf = os.path.relpath(p["elf"], sim).replace(os.sep, "/")
    elf = quoted(elf) if re.search(r"[^\w./-]", elf) else elf
    alone, wiring = wired(scan.found or {}, buses, got["asked"], p["elf"], got["sent"])
    lines = "".join(f"# {n}.\n" for n in notes) + "".join(f"# {x[0].upper()}{x[1:]}.\n" for x in got["stopped"]) + wiring
    if pins:
        say("pins it set up: " + ", ".join(f"{k} {v}" for k, v in pins.items()))
    sim.mkdir(exist_ok=True)
    good_head = f"# Written by `simora init`: the first line of the app, as the firmware printed it in a run. Build first: {p['build']}\n# Go on from here: parts on the buses, pins to drive and to expect (docs/init.md).\n{lines}"
    bad_head = f"# The twin of {good.name}, must fail: it says that the same line never comes. It shows that the check sees the firmware's real output;\n# as {good.name} grows, put a real fault here (a part at another address or on another pin, a button never pressed).\n{lines}"
    for f, head, step in ((good, good_head, f"  - expect: {{uart: {quoted(text)}, within: {within}s}}\n"), (bad, bad_head, f"  - expect: {{uart: {quoted(text)}, absent: true, within: {within}s}}\n")):
        with open(f, "x", encoding="utf-8") as out:   # x: never over a file that came in the meantime
            out.write(scenario_text(p, b, elf, step, head))
    for n in [*notes, *got["stopped"], *alone]:
        say(f"note: {n}")
    with ThreadPoolExecutor(2) as pool:
        reports = list(pool.map(lambda f: run(f, sim / ".simora" / f.stem), (good, bad)))
    results = list(zip((good, bad), ("pass", "fail"), reports))
    for f, want, rep in results:
        say(f"{'ok  ' if rep['result'] == want else 'WRONG'} {_short(f)}: {rep['result']}" + (", as it must" if rep["result"] == want == "fail" else f" ({rep.get('error', '')})" if rep["result"] == "error" else ""))
    shutil.rmtree(work, ignore_errors=True)
    if any(rep["result"] != want for _, want, rep in results):
        return 1
    if note := results[0][2].get("clock", {}).get("note"):
        say(f"clock: {note}")
    say(f"next: {command()} run {_short(good)}")
    if (p["root"] / "platformio.ini").exists():
        if line := pio_link(p["root"]):
            say(line)
    return 0


def _short(f: Path) -> str:
    try:
        return str(f.relative_to(Path.cwd()))
    except ValueError:
        return str(f)


def main(path: Path, env: str | None, board: str | None) -> int:
    try:
        return init(path, env, board)
    except (Stop, EngineError, ValueError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2
