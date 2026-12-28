# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora app --project <folder | file.elf>`: a project of the user's own in the workbench (phase 31/04). It is found and built as `simora init` does it (init.py), with
its own platformio.ini; the page shows no editor and none of its source files is written. The firmware is copied before a run, so a new build does not disturb it."""
import json
import re
import shutil
import tempfile
from pathlib import Path

from .appboards import BOARDS
from .build import FIRMWARE
from .elfsym import RADIO, symbols
from .engines.espemu import GPIOS
from .engines.renode import EngineError
from .init import ROM, SYSTEM, Stop, _arch, board_keys, board_of, find, listen
from .pinscan import LATE, Scan
from .stm32gen import HAND_CHIPS, load


# The lines of the ROM, the bootloader and the system's start (init.py), as a pattern for the page: its console folds them away as "Boot log".
BOOT = f"{ROM.pattern}|^[EWIDV] \\(\\d+\\) (?:{'|'.join(re.escape(t) for t in sorted(SYSTEM - {'wifi', 'phy', 'pp', 'net80211'}))}): "


def workbench_board(p: dict) -> str:
    """The board of the page for a project: the very one that platformio.ini names, else the first with the same chip."""
    keys = board_of(p["mcu"])
    same = [k for k, b in BOARDS.items() if all(b["board"].get(n) == v for n, v in keys.items())]
    if not same:
        raise Stop(f"{p['what']}: the workbench has no board with this chip; `simora init` and `simora run` do run the project")
    return next((k for k in same if BOARDS[k]["verino"] == p.get("pio_board")), same[0])


def chip_pins(board: dict) -> list:
    """Every pin of the chip: the firmware's pins are fixed, also those that a dev board uses itself."""
    p = board.get("platform", "")
    if board["engine"] != "renode":
        return [f"GPIO{n}" for n in GPIOS[board["machine"]]]
    if p.endswith("nrf52840.repl"):
        return [f"P0.{n:02}" for n in range(32)] + [f"P1.{n:02}" for n in range(16)]
    if "imxrt" in p:
        return []   # by the board's header only: a GPIO port has gaps
    ports = sorted(u["name"][4:] for u in load(p[6:] if p.startswith("stm32:") else HAND_CHIPS[p[7:]])["peripherals"] if re.fullmatch(r"GPIO[A-H]", u["name"]))
    return [f"P{port}{n}" for port in ports for n in range(16)]


class OwnProject:
    def __init__(self, path: Path, env: str | None = None, chip: str | None = None, say=print):
        self.path, self.env, self.chip = Path(path), env, chip
        self.heard = {}   # (ELF file, its time, size) -> {"uart": its console, "pins", "buses": pinscan.Scan.found}
        self.p = self.look(say)
        self.board = workbench_board(self.p)
        self.now = {"pins": {}, "buses": {}}   # of the newest firmware that ran

    def look(self, say=lambda s: None) -> dict:
        """The project as it is now; built when its files are newer than the firmware (PlatformIO). Stop with the reason."""
        p = find(self.path, self.env, self.chip, say, writes=False)
        _arch(p["elf"], board_of(p["mcu"]) or {"engine": "renode"})
        return p

    def about(self) -> dict:
        """For the page (message `catalog`, key `own`)."""
        p = self.p
        return {"name": p["root"].name, "kind": p["kind"], "what": p["what"], "path": str(p["root"]), "elf": str(p["elf"]), "board": self.board, "builds": p["kind"] == "PlatformIO", "build": p["build"], "boot": BOOT, "pins": chip_pins(BOARDS[self.board]["board"]), **self.found()}

    def found(self) -> dict:
        """What the page offers first: the pins that the firmware has set up, and its I2C buses."""
        return {"used": self.now["pins"], "units": self.now["buses"]}

    def i2c(self) -> dict:
        """{bus: (SDA, SCL)} of the firmware, for appparts.resolve_parts."""
        return {k: (v["sda"], v["scl"]) for k, v in self.now["buses"].items() if "sda" in v}

    def first_look(self) -> None:
        """Before the page opens: the firmware runs for a moment, so that its pins can be offered."""
        with tempfile.TemporaryDirectory(prefix="simora-look-") as t:
            try:
                self.ask(self.p, board_keys(self.p)[0], Path(t))
            except EngineError:   # said when it is run (esp-emulator is not there)
                pass

    def ask(self, p: dict, board: dict, work: Path) -> dict:
        """The UART that the firmware prints on (Renode boards), its pins and buses, from a short run of each new build."""
        st = p["elf"].stat()
        key = str(p["elf"]), st.st_mtime_ns, st.st_size
        if key not in self.heard:
            scan = Scan(board)
            try:
                uart = listen(p, board, work, scan)["uart"]
            except Stop:   # it prints nothing: the board's usual one
                uart = BOARDS[self.board]["board"].get("uart", "")
            self.heard[key] = {"uart": uart, **(scan.found or {"pins": {}, "buses": {}})}
        self.now = self.heard[key]
        return self.now

    def spec(self, p: dict, spec: dict, work: Path) -> tuple:
        """(the workbench's session for its own board and parts with the firmware's needs put in, notes)."""
        b, notes = board_keys(p)
        seen = self.ask(p, b, work)
        if b["engine"] == "renode":
            b["uart"] = seen["uart"]
        parts = {k: v for k, v in spec["board"].items() if k in ("parts", "gpio_parts", "buses")}
        i2c = {k: v for k, v in seen["buses"].items() if "sda" in v}
        for q in parts.get("parts", ()):
            if q["bus"] != "pin" and q["bus"] not in i2c:   # what the page asked for, or the workbench's own bus
                if i2c:
                    q["bus"] = next(iter(i2c))
                else:
                    notes = [*notes, f"{q['name']}: the firmware set up no I2C bus in its first {LATE:g} s, so nothing talks to it"]
        if b["engine"] != "esp-emu":
            parts.pop("buses", None)
        elif i2c:
            parts["buses"] = {k: {line: v[line] for line in ("sda", "scl")} for k, v in i2c.items()}
        out = {**spec, "board": {**b, "name": spec["board"]["name"], **parts}}   # none of the workbench's fixed clocks: the firmware sets its own
        if b.get("network"):
            services = out.setdefault("services", {})
            services.update({"mqtt": {}, "http": {"routes": []}})
            if "esp_bt_controller_enable" in symbols(p["elf"], RADIO):
                services["ble"] = {}
        if b["engine"] == "esp-emu":
            notes = [*notes, "Stacks, heap and the functions that ran are not read: esp-emulator, which runs this firmware, does not show the chip's memory"]
        return out, notes


def take_firmware(elf: Path, dest: Path) -> Path:
    """A copy of what the engines and the reports read: the ELF file, the flash images beside it, the app's object files."""
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for name in FIRMWARE:
        if (elf.parent / name).exists():
            shutil.copy2(elf.parent / name, dest / name)
    args = elf.parent / "flasher_args.json"
    if args.exists() and not (dest / "bootloader.bin").exists():   # `idf.py build`
        shutil.copy2(args, dest / args.name)
        for f in json.loads(args.read_text()).get("flash_files", {}).values():
            if (elf.parent / f).is_file() and not Path(f).is_absolute() and ".." not in Path(f).parts:
                (dest / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(elf.parent / f, dest / f)
    if (elf.parent / "src").is_dir():   # whose functions are the app's (simora/coverage.py)
        shutil.copytree(elf.parent / "src", dest / "src", ignore=lambda d, names: [n for n in names if (Path(d) / n).is_file() and not n.endswith(".o")])
    return Path(shutil.copy2(elf, dest / "firmware.elf"))


def build_errors(text: str) -> list:
    """The compiler's own messages of a failed build."""
    return [line for line in text.splitlines() if re.search(r"\b(error|undefined reference)\b", line)][:12]
