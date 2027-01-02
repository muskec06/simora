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
from .engines.espemu import GPIOS, WIFI
from .engines.renode import EngineError
from .init import ROM, SYSTEM, Stop, _arch, board_keys, board_of, find, listen
from .pinscan import LATE, Scan, hand_i2c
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
    if p.startswith("numicro:"):
        return [f"P{port}{n}" for port in "ABCDEFGH" for n in range(16)]
    if p.startswith("samd21:"):
        from .samd21 import part
        return sorted(part(p[7:])["pins"], key=lambda n: (n[1], int(n[2:])))
    if "imxrt" in p:
        return []   # by the board's header only: a GPIO port has gaps
    ports = sorted(u["name"][4:] for u in load(p[6:] if p.startswith("stm32:") else HAND_CHIPS[p[7:]])["peripherals"] if re.fullmatch(r"GPIO[A-H]", u["name"]))
    return [f"P{port}{n}" for port in ports for n in range(16)]


class OwnProject:
    def __init__(self, path: Path, env: str | None = None, chip: str | None = None, say=print):
        self.path, self.env, self.chip = Path(path), env, chip
        self.heard = {}   # (its time, size) of an ELF file -> {"uart": its console, "pins", "buses": pinscan.Scan.found}
        self.p = self.look(say)
        self.board = workbench_board(self.p)
        self.now, self.radio = {"pins": {}, "buses": {}}, bool(board_keys(self.p)[0].get("network"))   # of the newest firmware that ran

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
        """What the page offers first: the pins that the firmware has set up, and its buses; whether it has a radio."""
        two = hand_i2c(self.now["pins"], self.now["buses"])
        return {"used": self.now["pins"], "units": self.now["buses"], "radio": self.radio,   # hand: [sda, scl] pairs of an I2C bus without a unit
                "hand": None if BOARDS[self.board]["board"]["engine"] == "esp-emu" else [two, two[::-1]] if two else []}

    def first_look(self) -> None:
        """Before the page opens: the firmware runs for a moment, so that its pins can be offered."""
        with tempfile.TemporaryDirectory(prefix="simora-look-") as t:
            try:
                self.ask(self.p, Path(t))
            except EngineError:   # said when it is run (esp-emulator is not there)
                pass

    def ask(self, p: dict, work: Path) -> dict:
        """The UART that the firmware prints on (Renode boards), its pins and buses, from a short run of each new build."""
        board, _ = board_keys(p)
        self.radio = bool(board.get("network"))
        st = p["elf"].stat()
        key = st.st_mtime_ns, st.st_size   # a copy (take_firmware) keeps both
        if key not in self.heard:
            scan = Scan(board)
            try:
                uart = listen(p, board, work, scan)["uart"]
            except Stop:   # it prints nothing: the board's usual one
                uart = BOARDS[self.board]["board"].get("uart", "")
            self.heard[key] = {"uart": uart, **(scan.found or {"pins": {}, "buses": {}})}
        self.now = self.heard[key]
        return self.now

    def spec(self, p: dict, spec: dict, net: dict) -> tuple:
        """(the workbench's session for its own board and parts with the firmware's needs put in, notes); after `ask`. net: the network that the firmware
        looks for and the port that it serves, as the user gives them."""
        b, notes = board_keys(p)
        if b["engine"] == "renode" or self.now["uart"] == "usb":
            b["uart"] = self.now["uart"]
        parts = {k: v for k, v in spec["board"].items() if k in ("parts", "gpio_parts")}
        buses = self.now["buses"]
        if not any("sda" in v for v in buses.values()):
            notes += [f"{q['name']}: the firmware set up no I2C bus in its first {LATE:g} s, so nothing talks to it; if it drives the wires by hand, choose that as the part's bus" for q in parts.get("parts", ())
                      if q["bus"].startswith(("i2c", "lpi2c")) and q["bus"] != "i2c"]
        if b["engine"] == "esp-emu" and buses:
            parts["buses"] = {k: {line: pin for line, pin in v.items() if line != "cs"} for k, v in buses.items()}
        out = {**spec, "board": {**b, "name": spec["board"]["name"], **parts}}   # none of the workbench's fixed clocks: the firmware sets its own
        if b.get("network"):
            notes = [n for n in notes if "access point" not in n] + [self._network(out["board"], net)]
            services = out.setdefault("services", {})
            services.update({"mqtt": {}, "http": {"routes": []}})
            if "esp_bt_controller_enable" in symbols(p["elf"], RADIO):
                services["ble"] = {}
        if b["engine"] == "esp-emu":
            notes = [*notes, "Stacks, heap and the functions that ran are not read: esp-emulator, which runs this firmware, does not show the chip's memory"]
        return out, notes

    @staticmethod
    def _network(board: dict, net: dict) -> str:
        """Puts the access point and the served port into the board; what to tell."""
        ssid, password, port = str(net.get("ssid") or ""), str(net.get("password") or ""), net.get("port") or 80
        if not isinstance(port, int) or not 0 < port < 65536:
            raise Stop("the port of the device's web server: a number from 1 to 65535")
        board["serve"] = [port]
        if not ssid:
            return f"The radio finds one network, {WIFI['ssid']} with the password {WIFI['password']}; give the one that your firmware looks for under Wi-Fi"
        if len(ssid.encode()) > 32 or password and not 8 <= len(password) <= 63:
            raise Stop("Wi-Fi: a network's name has at most 32 bytes, its password 8 to 63 characters, or none for an open network")
        board["wifi"] = {"ssid": ssid, "password": password}
        return f"The radio finds one network, {ssid}"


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
