# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Renode engine adapter: starts Renode with its monitor on a TCP port and drives it command by command.

Lessons (docs/lessons.md): the monitor speaks telnet. It opens with DO BINARY, WILL ECHO, WILL SGA,
WONT LINEMODE and, if the client does not answer, waits about 13 s before it serves the first prompt;
answering at once cuts start-up from ~16 s to ~3.5 s. A command sent before the first prompt loses its
start, so the client waits for a prompt after every command. Errors come back as text, so every answer
is checked for them.
"""
import atexit
import fcntl
import hashlib
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path

from ..bridge import wire_edges
from ..check import USB, service_uart
from ..elfsym import symbols
from ..numicro import on_i2c
from ..runutil import free_port
from .lines import LineTimes

ANSI = re.compile(rb"\x1b\[[0-9;]*m|\xff[\xfb-\xfe].|\xff\xfa.*?\xff\xf0", re.S)
PROMPT = re.compile(r"\((?:monitor|[\w.-]+)\) $")
ERRORS = ("There was an error", "No such command", "Could not", "Exception")
HERE = Path(__file__).resolve().parent   # resolved: a virtual environment can come in by its lib64 link (Fedora)
SOCKET_I2C = HERE / "SocketI2C.cs"
IMXRT_FLEXPWM = HERE / "ImxrtFlexPwm.cs"
NRF_SERIAL = HERE / "NrfSerial.cs"
NRF_UART = HERE / "NrfUart.cs"
NRF_ANALOG = HERE / "NrfAnalog.cs"
NRF_COUNT = HERE / "NrfCount.cs"
NRF_POWER = HERE / "NrfPower.cs"
NUMICRO = HERE / "Numicro.cs"
SAMD21 = HERE / "Samd21.cs"   # with Samd21Sercom.cs and the others, one text (model_file)
IMXRT_ADC_MODEL = HERE / "ImxrtAdc.cs"
CLOCK_GATE = HERE / "ClockGate.cs"
DWT = HERE / "Dwt.cs"
CLOCK_TREE = HERE / "ClockTree.cs"
STM32_OTG = HERE / "Stm32Otg.cs"
STM32_USB_FS = HERE / "Stm32UsbFs.cs"
USB_COMPUTER = HERE / "UsbComputer.cs"
FLASH_KEEP = HERE / "FlashKeep.cs"
STM32_UART = HERE / "Stm32Uart.cs"   # every USART, UART and LPUART of the STM32, with the time of a byte
UART_PINS = HERE / "UartPins.cs"
CHIP_SETUP = HERE / "ChipSetup.cs"
IMXRT_REGS = HERE / "ImxrtRegs.cs"
IMXRT_LPI2C = HERE / "ImxrtLpi2c.cs"
IMXRT_WDOG = HERE / "ImxrtWdog.cs"
IMXRT_GPIO = HERE / "ImxrtGpio.cs"   # the two interrupt outputs of each GPIO
IMXRT_LPUART = HERE / "ImxrtLpuart.cs"   # with the time of a byte
IMXRT_EDMA = HERE / "ImxrtEdma.cs"   # and the DMAMUX
IMXRT_PIT = HERE / "ImxrtPit.cs"
IMXRT_UART_DMA = {1: 2, 3: 4, 5: 6, 7: 8, 2: 66, 4: 68, 6: 70, 8: 72}   # LPUART -> the DMAMUX source of its transmitter; its receiver is the next one
IMXRT_FLEXSPI = HERE / "ImxrtFlexSpi.cs"
IMXRT_FLEXCAN = HERE / "ImxrtFlexCan.cs"
GPIO_WATCH = HERE / "GpioWatch.cs"
LINE_TIMES = HERE / "LineTimes.cs"
STM32F4_SYSCFG = HERE / "stm32f4-syscfg.repl"
STM32G0_EXTI = HERE / "Stm32G0Exti.cs"
STM32G0_RCC = HERE / "Stm32G0Rcc.cs"
STM32F1_RCC = HERE / "Stm32F1Rcc.cs"
STM32F1_AFIO = HERE / "Stm32F1Afio.cs"
STM32L4_RCC = HERE / "Stm32L4Rcc.cs"
# Platforms whose EXTI takes GPIO lines through SYSCFG (EXTICR at SYSCFG + 0x08): the overlay's address.
SYSCFG_AT = {"stm32f4.repl": "0x40013800", "stm32l151.repl": "0x40010000"}
G0_GPIO_BASE = 64   # Stm32G0Exti.cs: GPIO inputs at 64 + 16 * port + pin
ANALOG_SIGNAL = HERE / "AnalogSignal.cs"   # part of every ADC of ours (model_file)
STM32F4_ADC = HERE / "Stm32F4Adc.cs"
STM32H7_PWR = HERE / "Stm32H7Pwr.cs"
STM32H7_RCC = HERE / "Stm32H7Rcc.cs"
STM32H7_SPI = HERE / "Stm32H7Spi.cs"
STM32F4_DMA = HERE / "Stm32F4Dma.cs"
STM32_CHANNEL_DMA = HERE / "Stm32ChannelDma.cs"
STM32_FLASH = HERE / "Stm32Flash.cs"
FLASH_TELL = HERE / "FlashTell.cs"   # erases of Renode's own F4 and H7 flash units
FLASH_TELLS = {"f4": "flashTell", "h7": "flashTell", "f7": "flash_regs", "nrf52": "nvmc", "m031": "fmc", **dict.fromkeys(("f1", "g0", "c0", "g4", "l4"), "flash_controller")}
STM32_LP_PWR = HERE / "Stm32LpPwr.cs"
STM32G0_RTC = HERE / "Stm32G0Rtc.cs"
STM32_ADC = HERE / "Stm32Adc.cs"
STM32F1_RTC = HERE / "Stm32F1Rtc.cs"
STM32F4_PWR = HERE / "Stm32F4Pwr.cs"
STM32_I2C = HERE / "Stm32I2c.cs"   # the I2C v1 master (F1, F4, L1) in place of STM32F1_I2C
STM32_I2C_V2 = HERE / "Stm32I2cV2.cs"   # the I2C v2 master (F7, G0, L4...) in place of STM32F7_I2C
STM32_IWDG = HERE / "Stm32Iwdg.cs"
STM32_TIMER = HERE / "Stm32Timer.cs"
STM32_SUPPLY = HERE / "Stm32Supply.cs"   # with the first `supply` step
TRANSCEIVER = HERE / "Transceiver.cs"   # text of Stm32Uart.cs, NrfUart.cs and ImxrtLpuart.cs
STM32_DMA_ASK = HERE / "Stm32DmaAsk.cs"   # text of both DMA models
STM32_FDCAN = HERE / "Stm32Fdcan.cs"
CAN_BRIDGE = HERE / "CanBridge.cs"
# (register, CPOL mask, CPHA mask) of the other chips' SPI units: LPSPI TCR, SPIM CONFIG
SPI_MODE_BITS = {**{f"imxrt:lpspi{n}": (0x40394060 + 0x4000 * (n - 1), 1 << 31, 1 << 30) for n in range(1, 5)},
                 **{f"nrf:spi{n}": (a + 0x554, 4, 2) for n, a in enumerate((0x40003000, 0x40004000, 0x40023000, 0x4002F000))}}
SOCKET_SPI = HERE / "SocketSPI.cs"
SPI_NOBODY = HERE / "SpiNobody.cs"
PIN_PARTS = HERE / "PinParts.cs"
WAVES = HERE / "Waves.cs"
PULLS = HERE / "Pulls.cs"
POWER_TIME = HERE / "PowerTime.cs"
FUNCTIONS = HERE / "Functions.cs"
RAM_FILL = HERE / "RamFill.cs"
I2C_HOLD = HERE / "I2cHold.cs"


def gpio_ref(port: str) -> str:
    """Peripheral name of a GPIO port: gpioPortA on STM32, gpio5 on the i.MX RT, gpio0 on the nRF52840
    (pins.parse gives \"rt5\", \"nrf0\")."""
    return f"gpio{port[-1]}" if port.startswith(("rt", "nrf")) else f"gpioPort{port}"


def pin_named(ref: str, imxrt: bool = False) -> str:
    """The pin of a peripheral's line: gpioPortA:4 is PA4, gpio0:11 P0.11 on the nRF52840 and gpio5:3 GPIO5_IO03 on the i.MX RT."""
    port, _, n = ref.partition(":")
    if port.startswith("gpioPort"):
        return f"P{port[8:]}{n}"
    return f"GPIO{port[4:]}_IO{int(n):02d}" if imxrt else f"P{port[4:]}.{int(n):02d}"


_links = {}   # folder or file with a space in its path -> a link to it without one


def link_folder(path: Path):
    """Renode's monitor ends a path at a space ("Could not tokenize"): commands name such a folder by a link."""
    folder = str(path if Path(path).is_dir() else Path(path).parent)
    if re.search(r"\s", folder) and folder not in _links:
        at = Path(tempfile.mkdtemp(prefix="simora-link-"))
        atexit.register(shutil.rmtree, at, ignore_errors=True)   # the link goes, not what it points to
        (at / "d").symlink_to(folder, target_is_directory=True)
        _links[folder] = str(at / "d")
    if Path(path).is_file() and re.search(r"\s", Path(path).name) and str(path) not in _links:
        at = Path(tempfile.mkdtemp(prefix="simora-link-"))
        atexit.register(shutil.rmtree, at, ignore_errors=True)
        (at / "f").symlink_to(path)
        _links[str(path)] = str(at / "f")


def by_links(line: str) -> str:
    for folder in sorted(_links, key=len, reverse=True):
        line = line.replace(folder, _links[folder])
    return line


def spawn_renode(exe: str, stderr):
    proc = subprocess.Popen([exe, "--console", "--plain", "--disable-gui", "--hide-log", "--config", str(renode_config())],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr)
    os.set_blocking(proc.stdout.fileno(), False)
    return proc


def models_ready(exe: str) -> None:
    """compile_models once per Renode and set of models: two Renodes that store the same new model at once end with "being used by
    another process". The first caller compiles, the others wait. A stamp in Simora's cache remembers it, so later starts cost nothing."""
    digest = hashlib.sha256(f"{Path(exe).resolve()} {Path(exe).stat().st_mtime_ns}".encode())
    for p in sorted(HERE.glob("*.cs")):
        digest.update(model_file(p).read_bytes())
    stamp = renode_config().with_name("models.stamp")
    with open(stamp.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not stamp.exists() or stamp.read_text() != digest.hexdigest():
            if compile_models(exe):   # a failure shows up again, with its message, when a session includes the model
                stamp.write_text(digest.hexdigest())


def keep_exti(repl: str) -> str:
    """Renode's stm32f746.repl connects every pin to SYSCFG, then names the timer pins again for their input captures. A later
    connection replaces the first, so those pins had no EXTI line: the SYSCFG connection joins them here."""
    ports = {m[1]: int(m[2]) for m in re.finditer(r"^gpioPort([A-K]): .*\n(?:(?:    .*)?\n)*?    \[0-\d+\] -> syscfg#(\d+)@", repl, re.M)}
    out, port = [], None
    for ln in repl.split("\n"):
        if ln[:1].strip():
            m = re.match(r"gpioPort([A-K]):$", ln)
            port = ports.get(m[1]) if m else None
        elif port is not None and (m := re.match(r"    (\d+) -> (timer.*)$", ln)):
            ln = f"    {m[1]} -> syscfg#{port}@{m[1]} | {m[2]}"
        out.append(ln)
    return "\n".join(out)


def timer_pins(repl: str) -> str:
    """Pin links to the inputs of a SimoraStm32Timer, each with its own number: 1000 x (channel + 1) + 16 x port + pin. With one number for
    all pins of a channel Renode joins them with OR, and a pull-up on PA0 held TIM2's channel 1 high for a counter on PA5; the timer
    itself follows the pin that is in alternate function mode, as the chip does."""
    ours, out, port = set(re.findall(r"^(timer\d+): Timers\.SimoraStm32Timer @", repl, re.M)), [], None
    for ln in repl.split("\n"):
        if ln[:1].strip():
            m = re.match(r"gpioPort([A-K]):", ln)
            port = ord(m[1]) - 65 if m else None
        elif port is not None and (m := re.match(r"\s+(\d+) ->", ln)):
            ln = re.sub(r"\b(timer\d+)@0?([0-3])\b", lambda t, at=16 * port + int(m[1]): f"{t[1]}@{1000 * (int(t[2]) + 1) + at}" if t[1] in ours else t[0], ln)
        out.append(ln)
    return "\n".join(out)


def part_of_samd21(path: Path) -> bool:
    """Samd21Sercom.cs and the others: Renode gets them in one text with Samd21.cs."""
    return path.name.startswith("Samd21") and path != SAMD21


def model_file(path) -> Path:
    """What to include for a C# model: the file, for one that uses AnalogSignal.cs, Stm32DmaAsk.cs, Transceiver.cs or UsbComputer.cs a file with both texts (kept beside Renode's cache)."""
    path = Path(path)
    text = path.read_text() if path.parent == ANALOG_SIGNAL.parent else ""
    if path == SAMD21:
        text += "".join(p.read_text() for p in sorted(HERE.glob("Samd21*.cs")) if part_of_samd21(p))
    shared = [other for word, other in (("SimoraVolts", ANALOG_SIGNAL), ("SimoraDmaAsk", STM32_DMA_ASK), ("SimoraOtherSide", TRANSCEIVER), ("SimoraUsbComputer", USB_COMPUTER)) if word in text]
    if not shared or path in shared:
        return path
    text += "".join(other.read_text() for other in shared)
    for word in ("SimoraVolts", "SimoraDmaAsk", "SimoraTransceiver", "SimoraOtherSide", "SimoraUsbComputer"):   # a name of its own in each file: at a class that an earlier file has too, Renode leaves out the
        text = re.sub(rf"\b{word}\b", word + path.stem, text)   # rest of the file (nRF52840, then a NuMicro in one process: "Could not resolve type")
    out = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "models" / f"{path.stem}-{zlib.crc32(text.encode()):08x}.cs"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(f".{os.getpid()}-{threading.get_ident()}")
        part.write_text(text)
        part.replace(out)
    return out


def compile_models(exe: str) -> bool:
    """Every C# model into Renode's compiler cache (21 s the first time, 4 s after that). Two Renodes that compile the same new
    model at once keep different assemblies and only one is cached; a snapshot of the other never loads ("incompatible").
    Renode reads the cache's list at its start, so a lock around the include does not help: compile before starting several."""
    proc = spawn_renode(exe, subprocess.DEVNULL)
    text = "".join(f"include @{model_file(p)}\n" for p in sorted(HERE.glob("*.cs")) if p not in (ANALOG_SIGNAL, USB_COMPUTER) and not part_of_samd21(p)) + "quit\n"
    os.set_blocking(proc.stdout.fileno(), True)
    out = proc.communicate(text.encode(), timeout=300)[0].decode(errors="replace")
    return proc.returncode == 0 and not any(e in out for e in ERRORS)



RESET_MARK = "simora: the chip restarts"   # in renode.log, by the machine's reset macro
FAULT_RX = re.compile(r"\[cpu: (0x[0-9A-Fa-f]+)\] (\w+) (?:from|to) non existing peripheral at (0x[0-9A-Fa-f]+)")
LOG_CAP = int(float(os.environ.get("SIMORA_ENGINE_LOG_MB", "20")) * (1 << 20))   # renode.log size before only errors are kept

class RenodePool:
    """Renode processes started ahead and waiting at their first prompt, so a live session does not wait for
    Renode itself (1.6 s, S3-01). Only the server uses it: set POOL = RenodePool(exe, n)."""
    def __init__(self, exe: str, size: int = 1):
        self.exe, self.size = exe, size
        self.ready, self.lock = [], threading.Lock()
        self.includes = []   # C# models the sessions used: a new warm process loads them before it is taken
        self.platform = None   # (key, path) of the last session's platform: a warm process loads it too
        for _ in range(size):
            self._refill()

    def _refill(self):
        def go():
            models_ready(self.exe)
            proc = spawn_renode(self.exe, subprocess.DEVNULL)
            buf, deadline = b"", time.time() + 60
            while time.time() < deadline and proc.poll() is None:
                r, _, _ = select.select([proc.stdout], [], [], 0.2)
                if r:
                    buf += proc.stdout.read(65536) or b""
                    if PROMPT.search(ANSI.sub(b"", buf).decode(errors="replace").replace("\r", "")):
                        buf = b""
                        if not self._preload(proc):
                            break
                        with self.lock:
                            self.ready.append(proc)
                        return
            proc.kill()
        threading.Thread(target=go, daemon=True).start()

    def learn(self, path: str):
        with self.lock:
            if path not in self.includes:
                self.includes.append(path)

    def learn_platform(self, key: str, text: str | None, path: str):
        """The platform a session loaded: its text (a generated or copied file, kept in the pool's cache) or,
        for a file of Renode's own, its path. The next warm process creates the machine with it."""
        if text is not None:
            cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "platforms"
            cache.mkdir(parents=True, exist_ok=True)
            f = cache / f"{key}.repl"
            if not f.exists():
                f.write_text(text)
            path = str(f)
        with self.lock:
            self.platform = (key, path)

    @staticmethod
    def _ask(proc, line: str) -> bool:
        proc.stdin.write(f"{by_links(line)}\n".encode())
        proc.stdin.flush()
        buf, deadline = b"", time.time() + 60
        while True:
            if time.time() > deadline or proc.poll() is not None:
                return False
            r, _, _ = select.select([proc.stdout], [], [], 0.2)
            if r:
                buf += proc.stdout.read(65536) or b""
                text = ANSI.sub(b"", buf).decode(errors="replace").replace("\r", "")
                if PROMPT.search(text):
                    return not any(e in text for e in ERRORS)

    def _preload(self, proc) -> bool:
        proc.simora_included, proc.simora_platform = set(), None
        with self.lock:
            todo, platform = list(self.includes), self.platform
        for path in todo:
            if not self._ask(proc, f"include @{path}"):
                return False
            proc.simora_included.add(path)
        if platform:   # the machine of the last session's board, made ahead (1 s on an STM32F4, S3-02)
            if not (self._ask(proc, 'mach create "simora"') and self._ask(proc, f"machine LoadPlatformDescription @{platform[1]}")):
                return False
            proc.simora_platform = platform[0]
        return True

    def take(self, exe: str):
        with self.lock:
            proc = self.ready.pop(0) if self.ready and exe == self.exe else None
        if proc is not None:
            self._refill()
        return proc

    def close(self):
        with self.lock:
            for p in self.ready:
                p.kill()
            self.ready.clear()


POOL = None


def renode_config() -> Path:
    """Simora's own Renode config: the compiler cache on, so the C# models (include @x.cs) are compiled once
    per content instead of at every start (about 4 s of a BlackPill start, S3-01). The user's config is untouched."""
    d = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora"
    d.mkdir(parents=True, exist_ok=True)
    cfg = d / "renode.config"
    want = "[general]\ncompiler-cache-enabled = True\n"
    if not cfg.exists() or "compiler-cache-enabled = True" not in cfg.read_text():
        cfg.write_text(want)
    return cfg


def hand_wired(parts: dict) -> list:
    """The I2cWires (simora/bridge.py) of the parts whose I2C bus the firmware drives by hand."""
    return list({id(w): w for p in parts.values() if (w := getattr(p, "wires", None) or getattr(getattr(p, "server", None), "wires", None))}.values())


def by_bus(asked) -> dict:
    """[(bus, "0x76"), ...] as {bus: [address, ...]}, in order and once each; what the I2C standard reserves is no part."""
    out = {}
    for bus, address in asked:
        a = int(address, 16)
        if 0x08 <= a <= 0x77 and a not in out.setdefault(bus, []):
            out[bus].append(a)
    return {k: v for k, v in out.items() if v}


def spi_lines(text: str, named=str) -> dict:
    """What an engine's log says about SPI bytes that no part got, for spi_nobody(); the last line of a bus counts. named: a pin's name in the scenario."""
    out = {}
    for bus, n, pins in re.findall(r"nobody on SPI: (\w+) (\d+)([^\n]*)", text):
        out[bus] = int(n), {named(p): (int(b), int(t)) for p, b, t in re.findall(r"(\S+)=(\d+)/(\d+)", pins)}
    return out


class EngineError(RuntimeError):
    pass


class Renode:
    name = "renode"
    numicro = False   # a Nuvoton M031 or M032 (Numicro.cs)
    samd = False      # a Microchip SAM D21 (Samd21.cs)
    own = False       # one of the two: units of Simora's own that check their pins and clocks themselves

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=(), watch=(), spi=None, hostfwd=(), serials=None, can=None, kept=None, functions=None, waves=()):   # no network on Renode boards yet
        from ..pins import parse
        for f in (out, firmware, uart_path.parent, HERE, *([kept] if kept else [])):
            link_folder(f)
        self._start(exe, out / "renode.log")
        self.watch = list(watch)
        self._gpio_path, self._gpio_off = out / "gpio.log", 0
        try:
            self.version = self.cmd("version").splitlines()[0]
        except (EngineError, IndexError):
            self.version = "renode"
        self._include(SOCKET_I2C)
        if self.watch:
            self._include(GPIO_WATCH)
        if spi:
            self._include(SOCKET_SPI)
        self.pin_index = {}   # pins of single-wire sensors (PinParts.cs input order)
        for p in board.get("parts", []):
            if p["bus"] == "pin":
                for name in ([p["pin"]] if p.get("pin") else list(p["pins"].values())):   # trig/echo, sck/dout
                    self.pin_index.setdefault(name, len(self.pin_index))
        for srv in [s for s in (spi or {}).values() if s.wires]:   # SPI that the firmware drives by hand
            for name in [*srv.wires.values(), *srv.by_cs, *srv.by_dc]:
                self.pin_index.setdefault(name, len(self.pin_index))
        for w in hand_wired(parts):   # and I2C
            for name in w.pins.values():
                self.pin_index.setdefault(name, len(self.pin_index))
        for g in board.get("gpio_parts", []):   # a TM1637's lines: PinParts.cs answers its ACK
            if g.get("type") in ("tm1637", "shift165", "keypad"):   # a 74HC165's and a keypad's too
                for role in g["pins"]:
                    self.pin_index.setdefault(g["pins"][role], len(self.pin_index))
            if g.get("type") == "fan4":   # its tachometer's square wave
                self.pin_index.setdefault(g["pins"]["tach"], len(self.pin_index))
            if g.get("type") == "button" and g.get("pin"):   # timed levels for a press with contact bounce (Burst)
                self.pin_index.setdefault(g["pin"], len(self.pin_index))
            if g.get("type") in ("amux16", "amux8"):   # an analog multiplexer's select pins (SIG is an ADC input)
                for role in sorted(r for r in g["pins"] if r.startswith("s")):
                    self.pin_index.setdefault(g["pins"][role], len(self.pin_index))
        self._pins_path, self._pins_off, self._waves, self._violations = out / "pins.log", 0, [], []
        self._dac_path, self._dac_off = out / "dac.log", 0
        if self.pin_index:
            self._include(PIN_PARTS)
        self._wave_pins = list(waves)
        if waves:
            if taken := [p for p in waves if p in self.pin_index]:
                raise EngineError(f"drive {taken[0]}: a part of the board sits on that pin, so no wave can be put on it")
            self._include(WAVES)
        platform = board["platform"]
        if str(platform).startswith("simora:"):   # a platform file of Simora's own (simora/engines/<name>.repl)
            platform = str(HERE / platform[7:])
        name = Path(platform).name
        from .. import imxrtgen, numicro, samd21
        from ..stm32gen import usb_unit, DMIPS_PER_MHZ, HAND_CHIPS, HAND_FILES, bus_needs, clock_tree, cpu_mips, crystal_hz, family_of, generate, spi_mode_bits, i2c_rate, spi_rate
        family = family_of(platform)   # "f4", "g0", "f1" or None
        generated = str(platform).startswith("stm32:")
        chip = str(platform)[6:] if generated else HAND_CHIPS.get(name)   # whose setup is checked on strict boards
        if family:   # Simora's models these platforms use
            if family == "f7":
                self.adc, self.family = True, "f7"   # the same ADC block (RM0410 chapter 15), put in by platform_copy
            if family == "h7":
                self.adc, self.family = True, "h7"
            for cs in {"f4": (STM32F4_DMA, STM32F4_PWR, STM32_IWDG, STM32F4_ADC, STM32_I2C),
                       "g0": (STM32G0_EXTI, STM32G0_RCC, STM32_IWDG, STM32_CHANNEL_DMA, STM32_FLASH, STM32_LP_PWR, STM32G0_RTC, STM32_ADC, STM32_I2C_V2),
                       "c0": (STM32G0_EXTI, STM32G0_RCC, STM32_IWDG, STM32_CHANNEL_DMA, STM32_FLASH, STM32_LP_PWR, STM32G0_RTC, STM32_ADC, STM32_I2C_V2),
                       "f1": (STM32F1_RCC, STM32F1_AFIO, STM32_IWDG, STM32_CHANNEL_DMA, STM32_FLASH, STM32F4_PWR, STM32F1_RTC, STM32_ADC, STM32_I2C),
                       "l4": (STM32L4_RCC, STM32_IWDG, STM32_CHANNEL_DMA, STM32_FLASH, STM32_LP_PWR, STM32_ADC, STM32_I2C_V2),
                       "g4": (STM32_FDCAN, STM32L4_RCC, STM32_IWDG, STM32_CHANNEL_DMA, STM32_FLASH, STM32_LP_PWR, STM32G0_RTC, STM32_ADC, STM32_I2C_V2),
                       "f7": (STM32F4_DMA, STM32_IWDG, STM32_I2C_V2, STM32F4_ADC, STM32_FLASH, STM32F4_PWR), "h7": (STM32F4_DMA, STM32_IWDG, STM32_I2C_V2, STM32H7_SPI, STM32H7_RCC, STM32H7_PWR, STM32_ADC)}[family]:
                if (cs not in (STM32_CHANNEL_DMA, STM32_FLASH, STM32_LP_PWR, STM32G0_RTC, STM32F1_RTC, STM32_ADC) + (() if family == "f7" else (STM32F4_ADC,))) or generated or (family, cs) in (("h7", STM32_ADC), ("f7", STM32_FLASH), ("f7", STM32F4_PWR)):   # the hand F4 path loads the ADC with its SYSCFG overlay
                    self._include(cs)
        if generated:   # S2-22: generated from stm32-data, Simora's models already in (simora/stm32gen.py)
            self._include(STM32_TIMER)   # timers with encoder and external clock modes
            self._include(STM32_UART)
            self._include(STM32_I2C)     # I2C v1 units are SimoraStm32I2c
            self._include(STM32_I2C_V2)  # and v2 units SimoraStm32I2cV2
            if usb_unit(platform[6:].upper()):
                self._include(STM32_USB_FS)
            name = f"{platform[6:].upper()}.repl"
            platform = out / name
            platform.write_text(timer_pins(timed_uarts(generate(name[:-5], board.get("timer_hz"), board.get("systick_hz"), board.get("timer_hz_apb2")), board, family)))
            self.adc = family in ("f4", "f1", "l4", "g0", "g4", "c0")
            self.family = family
        elif numicro.is_numicro(platform):
            self._include(NUMICRO)
            self.numicro, self.own, self.family, self.adc = True, True, "m031", True
            part, name = platform[8:].upper(), f"{platform[8:].upper()}.repl"
            platform = out / name
            platform.write_text(numicro.generate(part, int(board.get("hse_hz") or numicro.HXT)))
        elif samd21.is_samd21(platform):
            self._include(SAMD21)
            self.samd, self.own, self.family, self.adc = True, True, "samd21", True
            part, name = platform[7:].upper(), f"{platform[7:].upper()}.repl"
            platform = out / name
            platform.write_text(samd21.generate(part, int(board.get("hse_hz") or 0)))
        elif name in HAND_FILES or name == "nrf52840.repl" or "imxrt" in name or board.get("timer_hz") or board.get("systick_hz"):
            src = Path(platform)
            if not src.is_absolute():
                src = Path(exe).resolve().parent / src
            text = src.read_text()
            for inc in re.findall(r'^using "(platforms/[^"]+)"\s*$', text, re.M):   # Renode's own file, read here
                text = text.replace(f'using "{inc}"', keep_exti((Path(exe).resolve().parent / inc).read_text()))
            text = timed_uarts(platform_copy(text, name, board), board, family)
            if "SimoraStm32Uart" in text:
                self._include(STM32_UART)
            text = re.sub(r"(?m)^dwt: .*\n(?:[ \t]+\S.*\n)*", "", text)   # Renode's cycle counter keeps one frequency: Dwt.cs in its place
            if "Timers.STM32_Timer @" in text:   # Simora's timer here too: a duty of 0 takes the output down at once
                self._include(STM32_TIMER)
                text = timer_pins(text.replace("Timers.STM32_Timer @", "Timers.SimoraStm32Timer @"))
            platform = out / name
            platform.write_text(text)
        if "imxrt" in name:
            self._include(IMXRT_GPIO)
            self._include(IMXRT_LPUART)
            self._include(IMXRT_FLEXSPI)
        nrf = name == "nrf52840.repl"
        if nrf:
            self._include(NRF_SERIAL)
            self._include(NRF_UART)
            self._include(NRF_ANALOG)
            self._include(NRF_COUNT)
            self.adc, self.family = True, "nrf52"
            self._include(NRF_POWER)
        self._machine(platform, exe)
        self.mips = int(board.get("mips") or (numicro.MIPS if self.numicro else samd21.MIPS if self.samd else cpu_mips("nrf52" if nrf else family)))
        self.cmd(f"sysbus.cpu PerformanceInMips {self.mips}")
        text = Path(platform).read_text() if Path(platform).is_absolute() and Path(platform).exists() else ""
        self._flash = re.findall(r"(?m)^(flash\w*): Memory\.MappedMemory @ sysbus (0x[0-9A-Fa-f]+)\n\s+size: (0x[0-9A-Fa-f]+)", text)
        if nrf:
            self.cmd("sysbus.clock Attach")
            self._watching = ["clock Watch"]
            if board.get("lenient"):   # units work without their pins (NrfSerial.cs, NrfUart.cs)
                for unit in ("i2c0", "i2c1", "serial2", "serial3", "uart0", "uart1"):
                    self.cmd(f"sysbus.{unit} Strict false")
        if self.numicro:
            self.cmd("sysbus.sys Attach")
            self.crystal_told = bool(board.get("hse_hz"))
            for a, b in board.get("pin_wires", ()):
                self.cmd(f"sysbus.sys WirePins {ord(a[1]) - 65} {a[2:]} {ord(b[1]) - 65} {b[2:]}")
            for a, b in board.get("uart_wires", ()):
                self.cmd(f"sysbus.{service_uart(board, a)} Join sysbus.{service_uart(board, b)}")
            if board.get("lenient"):   # units work without their clock and pins (Numicro.cs)
                self.cmd("sysbus.sys Strict false")
        if self.samd:
            self.cmd("sysbus.sys Attach")
            self.crystal_told = bool(board.get("hse_hz"))
            if board.get("lenient"):   # units work without their clock and pins (Samd21.cs)
                self.cmd("sysbus.sys Strict false")
        follow = bool(chip) and not (board.get("systick_hz") or board.get("timer_hz"))   # the clocks the firmware sets (ClockTree.cs)
        self.imxrt = "imxrt" in name
        if "imxrt" in name:   # the platform leaves the GPIO interrupts unwired: combined 0..15 and 16..31 of GPIO1..5
            repl = "".join(f"\ngpio{i}:\n    LowIRQ -> nvic@{80 + 2 * (i - 1)}\n    HighIRQ -> nvic@{81 + 2 * (i - 1)}\n" for i in range(1, 6))
            (out / "imxrt-gpio-irq.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-gpio-irq.repl'}")
            self._include(IMXRT_REGS)   # the pad multiplexer and the clock gates keep what the firmware writes
            for flips in ("iomuxc", "analog01", "analog03"):   # Renode's stand-ins: another value at every read
                self.cmd(f"sysbus Unregister sysbus.{flips}")
            (out / "imxrt-regs.repl").write_text("".join(
                f"\n{name}: Miscellaneous.SimoraImxrtRegs @ sysbus {base}\n    size: {size}\n    resetValue: {reset}\n" for name, base, size, reset in
                (("iomuxc", "0x401F8000", "0x4000", "0"), ("ccgr", "0x400FC068", "0x20", "0xFFFFFFFF"))) + "\nccmAnalog: Miscellaneous.SimoraImxrtAnalog @ sysbus 0x400D8000\n\nccm: Miscellaneous.SimoraImxrtCcm @ sysbus 0x400FC000\n    analog: ccmAnalog\n")
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-regs.repl'}")
            self.cmd(f"sysbus.ccm Tell {str(bool(board.get('systick_hz'))).lower()} {str(bool(board.get('pit_hz'))).lower()}")   # else SysTick and the PIT follow the firmware's clocks
            self._include(IMXRT_EDMA)   # the eDMA and its multiplexer (only tags in Renode); sources of the LPUARTs: dma_request_source_t of NXP's device header
            (out / "imxrt-dma.repl").write_text(
                "\nedma: DMA.SimoraImxrtEdma @ sysbus 0x400E8000\n    [0-16] -> nvic@[0-16]\n\ndmamux: DMA.SimoraImxrtDmaMux @ sysbus 0x400EC000\n    dma: edma\n"
                + "".join(f"\nlpuart{i}:\n    TxAsk -> dmamux@{s}\n    RxAsk -> dmamux@{s + 1}\n" for i, s in IMXRT_UART_DMA.items()))
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-dma.repl'}")
            self._include(IMXRT_LPI2C)   # Renode has no LPI2C model; LPI2C1..4 at 0x403F0000 + 0x4000 n, IRQs 28..31
            self._include(IMXRT_FLEXPWM)   # the platform's IMXRT_PWM is a stub: replace it (FlexPWM1..4)
            for i in range(1, 5):
                self.cmd(f"sysbus Unregister sysbus.pwm{i}")
            fp = "".join(f"\nfpwm{i}: Timers.SimoraImxrtFlexPwm @ sysbus {0x403DC000 + 0x4000 * (i - 1):#x}\n" for i in range(1, 5))
            (out / "imxrt-pwm.repl").write_text(fp)
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-pwm.repl'}")
            self._include(IMXRT_ADC_MODEL)   # Renode's IMXRT_ADC answers for channel 0 only
            for i in (1, 2):
                self.cmd(f"sysbus Unregister sysbus.adc{i}")
            (out / "imxrt-adc.repl").write_text("".join(
                f"\nadc{i}: Analog.SimoraImxrtAdc @ sysbus {0x400C4000 + 0x4000 * (i - 1):#x}\n    IRQ -> nvic@{66 + i}\n" for i in (1, 2)))
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-adc.repl'}")
            self._include(IMXRT_WDOG)   # WDOG1 and the SRC reset status register (reset reason survives the reset)
            self.cmd("sysbus Unregister sysbus.wdog1")
            (out / "imxrt-wdog.repl").write_text("\nsrc: Timers.SimoraImxrtSrc @ sysbus 0x400F8000\n\nwdog1: Timers.SimoraImxrtWdog @ sysbus 0x400B8000\n")
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-wdog.repl'}")
            self.cmd("sysbus.src Attach")
            self._include(IMXRT_FLEXCAN)   # FlexCAN1 and FlexCAN2 (Renode has only address tags for them)
            fc = "".join(f"\ncan{i}: CAN.SimoraImxrtFlexCan @ sysbus {0x401D0000 + 0x4000 * (i - 1):#x}\n    IRQ -> nvic@{35 + i}\n" for i in (1, 2))
            (out / "imxrt-can.repl").write_text(fc)
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-can.repl'}")
            lp = "".join(f"\nlpi2c{i}: I2C.SimoraImxrtLpi2c @ sysbus {0x403F0000 + 0x4000 * (i - 1):#x}\n    IRQ -> nvic@{27 + i}\n"
                         for i in range(1, 5))
            (out / "imxrt-lpi2c.repl").write_text(lp)
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-lpi2c.repl'}")
            self._include(IMXRT_PIT)   # PIT (only a tag in Renode): Verino's AnalogStream takes a sample per interrupt
            pit_hz = int(board.get("pit_hz", 24_000_000))   # PERCLK as the firmware assumes it (VR_MCUX_PIT_HZ)
            (out / "imxrt-pit.repl").write_text(f"\npit: Timers.SimoraImxrtPit @ sysbus 0x40084000\n    frequency: {pit_hz}\n"
                                                "    IRQ -> nvic@122\n")
            self.cmd(f"machine LoadPlatformDescription @{out / 'imxrt-pit.repl'}")
        if family:   # IWDG + reset flags: hooks on RCC and NVIC (Stm32Iwdg.cs)
            self.cmd("sysbus.iwdg Attach")
            self._watching = ["iwdg Attach"]
            self._supply_family = "f411" if "STM32F411" in (chip or "").upper() else family
            for dma in re.findall(r"(?m)^(dma\d*): DMA\.SimoraStm32", text)[:1]:   # one for both: hooks on the UARTs and SPI units (Stm32DmaAsk.cs)
                self.cmd(f"sysbus.{dma} Watch")
                self._watching.append(f"{dma} Watch")
            if "SimoraStm32F1Afio" in text:
                self.cmd("sysbus.afioRegs Watch")
                self._watching.append("afioRegs Watch")
        if not re.search(r'cpuType: "cortex-m0', text) and not re.search(r"(?m)^dwt: ", text):   # the M0 and M0+ have no cycle counter
            self._include(DWT)
            self.cmd('machine LoadPlatformDescriptionFromString "dwt: Miscellaneous.SimoraDwt @ sysbus 0xE0001000"')
            self.cmd("sysbus.dwt Attach")
        if chip:
            self._include(CLOCK_TREE)
            self.cmd(f'machine LoadPlatformDescriptionFromString "clockTree: Miscellaneous.SimoraClockTree @ sysbus 0xDFF60000 {{ family: \\"{family}\\" }}"')
            self.cmd(f'sysbus.clockTree Attach {int(board.get("hse_hz") or crystal_hz(chip))} {str(follow).lower()} "{clock_tree(chip, text)}"')
            self._watching += ["clockTree Watch"]
            self._clock = {k: board.get(k) for k in ("systick_hz", "timer_hz", "timer_hz_apb2", "hse_hz")}
        if name in SYSCFG_AT and not generated:   # EXTI through SYSCFG (all ports, not only A)
            ports = sorted(set(re.findall(r"gpioPort([A-K])\b", self.cmd("peripherals"))))
            repl = STM32F4_SYSCFG.read_text().replace("0x40013800", SYSCFG_AT[name])
            if name == "stm32f4.repl":
                self._include(STM32F4_ADC)
                self.adc = True
                repl += f"adc1: Analog.SimoraStm32F4Adc @ sysbus 0x40012000\n    IRQ -> nvic@18\n    DmaRequest -> dma1@100 | dma2@100\n    TimerHz: {int(board.get('timer_hz') or 10000000)}\n"
                # The RTC wake-up timer reaches the NVIC through EXTI line 22 (RTC_WKUP), as on the chip; the
                # platform leaves WakeupIRQ unconnected, so STOP mode never ended by the timer.
                repl += "\nrtc:\n    WakeupIRQ -> exti@22 | pwr@1\n"   # pwr: STANDBY wake-up (Stm32F4Pwr.cs)
            repl += "".join(f"\ngpioPort{p}:\n    [0-15] -> syscfg#{ord(p) - ord('A')}@[0-15]\n" for p in ports)
            (out / "syscfg.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / 'syscfg.repl'}")
            if name == "stm32f4.repl":   # PA0 is also the WKUP pin of STANDBY
                (out / "pwr.repl").write_text("gpioPortA:\n    0 -> pwr@0\n")
                self.cmd(f"machine LoadPlatformDescription @{out / 'pwr.repl'}")
        if waves:
            repl = f"tzwaves: Miscellaneous.SimoraWaves @ sysbus 0xDFEF0000\n    outputs: {len(waves)}\n"
            for i, name in enumerate(waves):
                port, n = parse(name, "renode")
                repl += f"    {i} -> {gpio_ref(port)}@{n}\n"
            (out / "waves.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / 'waves.repl'}")
        if self.pin_index:   # sensor and wiring in one description, both directions per pin
            self.pin_inputs = max(8, len(self.pin_index))
            repl = (f'tzpins: Miscellaneous.SimoraPinParts @ sysbus 0xDFFF0000\n    path: "{self._pins_path}"\n'
                    f'    inputs: {self.pin_inputs}\n')
            ports = {}
            for name, i in self.pin_index.items():
                port, n = parse(name, "renode")
                repl += f"    {i} -> {gpio_ref(port)}@{n}\n"
                ports.setdefault(port, []).append(f"    {n} -> tzpins@{i}")
            for port, lines in ports.items():
                repl += f"\n{gpio_ref(port)}:\n" + "\n".join(lines) + "\n"
            (out / "pins.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / 'pins.repl'}")
            for name, i in self.pin_index.items():   # releasing a line = switching to input, or open drain
                port, n = parse(name, "renode")
                self.cmd(f"sysbus.tzpins WatchMode {i} \"{gpio_ref(port)}\" {n}")
        self._pulls = not self.samd   # an input that nobody drives follows its pull-up; the SAM D21's port does it itself
        if self._pulls:
            self._include(PULLS)
            self.cmd('machine LoadPlatformDescriptionFromString "tzpulls: Miscellaneous.SimoraPulls @ sysbus 0xDFEE0000"')
            for port in sorted(set(re.findall(r"\b(gpioPort[A-K]|gpio[1-5])\b" if self.imxrt else r"\b(gpioPort[A-K]|gpio[01])\b", self.cmd("peripherals")))):
                self.cmd(f'sysbus.tzpulls Watch "{port}"')
                self._watching = [*getattr(self, "_watching", []), f'tzpulls Watch "{port}"']   # its hooks are not in a snapshot
            for name in [*self.pin_index, *waves]:   # its level comes from a part or a wave
                port, n = parse(name, "renode")
                self.cmd(f'sysbus.tzpulls Told "{gpio_ref(port)}" {n}')
        for srv in [s for s in (spi or {}).values() if s.wires]:
            w = " ".join(str(self.pin_index[srv.wires[k]]) if k in srv.wires else "-1" for k in ("sck", "mosi", "miso"))
            cs = " ".join([*(f"{self.pin_index[c]}:{wire_edges(p.model)}:{c}" for c, p in srv.by_cs.items()),
                           *(f"{self.pin_index[d]}:--:{d}" for d in srv.by_dc)])
            self.cmd(f'sysbus.tzpins ArmWires {srv.port} {w} "{cs}"')
        for w in hand_wired(parts):
            self.cmd(f"sysbus.tzpins ArmI2c {w.port} {self.pin_index[w.pins['sda']]} {self.pin_index[w.pins['scl']]}")
        lines_of_tm = {p for g in board.get("gpio_parts", []) if g.get("type") == "tm1637" for p in g["pins"].values()}
        if self.watch:   # watcher and wiring in one description: an @ none peripheral has no name later
            repl = f'tzgpio: Miscellaneous.SimoraGpioWatch @ none\n    path: "{self._gpio_path}"\n'
            ports = {}
            for i, name in enumerate(self.watch):
                port, n = parse(name, "renode")
                if name in lines_of_tm and (nrf or self.imxrt or self.samd):   # an open-drain line there is released by direction: PinParts.cs knows its level
                    repl += f"\ntzpins:\n    {self.pin_inputs + self.pin_index[name]} -> tzgpio@{i}\n"
                    continue
                ports.setdefault(port, []).append(f"    {n} -> tzgpio@{i}")
            for port, lines in ports.items():
                repl += f"\n{gpio_ref(port)}:\n" + "\n".join(lines) + "\n"
            if getattr(self, "imxrt", False):   # a watched pin that is a FlexPWM output also gets that output
                for i, name in enumerate(self.watch):
                    if name in IMXRT_PWM:
                        m, sm, ch = IMXRT_PWM[name]
                        repl += f"\nfpwm{m}:\n    {ch}{sm} -> tzgpio@{i}\n"
            (out / "gpio.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / 'gpio.repl'}")
        self._bus_needs = lambda bus: bus_needs(chip, bus) if chip else ""

        def needs(bus: str, bridge: str):   # a bus without its pins or its clock reaches no part (strict boards, ChipSetup.cs)
            text = (bus_needs(chip, bus) if chip else
                    imxrtgen.bus_needs(bus) if getattr(self, "imxrt", False) else "")
            if text and not board.get("lenient"):
                self._load_chip_setup()
                self.cmd(f'{bridge} Needs "{bus}" "{text}"')
        for bus, srv in [(b, s) for b, s in (spi or {}).items() if not s.wires]:   # one peripheral per bus; chip selects wired from the ports
            names = list(srv.by_cs) + [d for d in srv.by_dc if d not in srv.by_cs]   # D/C pins of displays too
            at = f"{bus} 0" if bus.startswith("lpspi") else bus   # LPSPI registers children by address (chip select number)
            repl = f'tz{bus}: SPI.SimoraSocketSPI @ {at}\n    port: {srv.port}\n    pins: "{" ".join(names)}"\n'
            ports = {}
            for i, name in enumerate(names):
                port, n = parse(name, "renode")
                ports.setdefault(port, []).append(f"    {n} -> tz{bus}@{i}")
            for port, lines in ports.items():
                repl += f"\n{gpio_ref(port)}:\n" + "\n".join(lines) + "\n"
            (out / f"{bus}.repl").write_text(repl)
            self.cmd(f"machine LoadPlatformDescription @{out / f'{bus}.repl'}")
            needs(bus, f"sysbus.{bus}.tz{bus}")
            self.cmd(f'sysbus.{bus}.tz{bus} Selects "{bus}" {len(srv.by_cs)}')
            if self.own and not board.get("lenient"):   # the unit checks its pins and clock itself; it tells the mode and rate
                self.cmd(f'sysbus.{bus}.tz{bus} Needs "{bus}" ""; sysbus.{bus}.tz{bus} Rate "unit" 0 0 0 0 0')
            mode = spi_mode_bits(chip, bus) if chip else SPI_MODE_BITS.get(f"{'imxrt' if self.imxrt else 'nrf' if nrf else ''}:{bus}")
            if mode and not board.get("lenient"):
                self.cmd(f"sysbus.{bus}.tz{bus} {'ModeWritten' if self.imxrt else 'Mode'} " + " ".join(f"{v:#x}" for v in mode))
                hz = board.get("systick_hz") or (64_000_000 if family == "g0" else None)
                rate = ("nrf52", mode[0] - 0x554 + 0x524, 0, 0, 0) if nrf else spi_rate(chip, bus) if chip and (hz or follow) else None
                if rate:
                    self.cmd(f'sysbus.{bus}.tz{bus} Rate "{rate[0]}" {int(hz or 0)} {rate[1]:#x} {rate[2]} {rate[3]:#x} {rate[4]}')
        # Renode's STM32F1_I2C serves a multi-byte read from one slave Read: the bridge reads ahead. Simora's
        # SimoraStm32I2c (F1, F4 and generated v1 platforms) and SimoraStm32I2cV2 (G0, F7, L4...) ask for each byte, so
        # they must get exactly one.
        pfile = Path(platform) if Path(platform).is_absolute() else Path(exe).resolve().parent / platform
        read_ahead = 32 if not pfile.exists() or "I2C.STM32F1_I2C" in pfile.read_text() else 1
        seen = set()
        for p in board.get("parts", []):
            if not on_i2c(p) or p["bus"] == "i2c" or (p["bus"], p["address"]) in seen:   # one bridge per
                continue                                                         # address (parts behind a TCA9548A)
            seen.add((p["bus"], p["address"]))
            # "tzp_" keeps a part's name off the platform's own peripherals (a part called "rtc" next to the STM32 RTC)
            self.cmd(f'machine LoadPlatformDescriptionFromString "tzp_{p["name"]}: I2C.SimoraSocketI2C @ {p["bus"]} '
                     f'{p["address"]:#x} {{ port: {parts[p["name"]].port}; readAhead: {read_ahead} }}"')
            needs(p["bus"], f"sysbus.{p['bus']}.tzp_{p['name']}")
            if self.own and not board.get("lenient"):
                self.cmd(f'sysbus.{p["bus"]}.tzp_{p["name"]} Needs "{p["bus"]}" ""; sysbus.{p["bus"]}.tzp_{p["name"]} Rate "unit" 0 0 0 0')
            hz = board.get("systick_hz") or (64_000_000 if family == "g0" else None)
            rate = ("nrf52", 0, {"i2c0": 0x40003524, "i2c1": 0x40004524}.get(p["bus"], 0), 0, 0) if nrf else \
                i2c_rate(chip, p["bus"], 0 if follow else hz, board.get("timer_hz")) if chip and (hz or follow) else None
            if rate and rate[2]:
                self.cmd(f'sysbus.{p["bus"]}.tzp_{p["name"]} Rate "{rate[0]}" {rate[1]} {rate[2]:#x} {rate[3]:#x} {rate[4]}')
        self._include(SPI_NOBODY)
        self.cmd('machine LoadPlatformDescriptionFromString "spiNobody: Miscellaneous.SimoraSpiNobody @ sysbus 0xDFF20000"')
        self.cmd(f"sysbus.spiNobody Listen {'false' if board.get('pin_wires') else 'true'}")
        firmware, vectors = flash_image(firmware, out) if self.imxrt else (without_ram_zeros(firmware, out), None)
        self._include(RAM_FILL)
        self.cmd('machine LoadPlatformDescriptionFromString "ramFill: Miscellaneous.SimoraRamFill @ sysbus 0xDFF70000"')
        if board.get("ram") != "zero":   # a chip's RAM after power-up means nothing (RamFill.cs)
            self.cmd(f"sysbus.ramFill Fill {2 if kept else 1}")
        self.cmd(f"sysbus LoadELF @{firmware}")
        if vectors is not None:
            sp, pc = (int(self.cmd(f"sysbus ReadDoubleWord {vectors + n:#x}").split()[-1], 16) for n in (0, 4))   # Renode took them from its own guess
            start = f"cpu VectorTableOffset {vectors:#x}; cpu SP {sp:#x}; cpu PC {pc:#x}"
            self.cmd(start)
        for name_, address, size in self._flash if kept else ():   # after a power cut: the flash as it was
            self._flash_keep()
            self.cmd(f"sysbus.flashKeep Load @{kept}.{name_} {address}")
        for periph in os.environ.get("SIMORA_RENODE_NOISY", "").split():   # debugging: every access of these in renode.log
            self.cmd(f"logLevel -1 sysbus.{periph}")
            self.cmd(f"sysbus LogPeripheralAccess sysbus.{periph}")
        # A software reset (NVIC SYSRESETREQ) runs the machine's "reset" macro: without one the CPU restarts from
        # an empty vector table. The flash keeps what is in it, as on the chip, so the CPU is only told where the vectors are. An ELF
        # with bytes for RAM is loaded again; that costs up to 10 ms, and the code is translated anew.
        after = "; sysbus.clock Restore" if nrf else f"; {start}" if vectors is not None else ""   # pin levels from outside: NrfPower.cs
        if generated and family == "f1":   # Renode connects the timers' default pins only at a write of AFIO_MAPR; the chip has them from the reset
            remap = "sysbus WriteDoubleWord 0xDFFC0004 0"
            self.cmd(remap)
            after += f"; {remap}"
        table = vectors_in_flash(firmware, self._flash)
        again = f"sysbus LoadELF @{firmware}" if table is None else f"cpu VectorTableOffset {table:#x}"
        self._reset = f'macro reset "{again}{after}; log \'{RESET_MARK}\' 3"'   # the mark: resets()
        self.cmd(self._reset)
        self.gdb_port = int(os.environ.get("SIMORA_GDB") or 0)   # simora run --gdb PORT (plan S3-08e)
        if self.gdb_port:   # Renode's own GDB server; run_for then runs the emulation free (_follow)
            self.cmd(f"machine StartGdbServer {self.gdb_port} false")
        elif os.environ.get("SIMORA_ADVANCE_IMMEDIATELY", "1") != "0":   # 0: the old way, for comparisons
            # While every CPU sleeps (WFI) Renode would let virtual time pass at host speed and spin; advancing at
            # once to the next timer event cost an idle BlackPill 0.32 instead of 1.59 CPU s per virtual second and
            # ran it 5x faster than real time (measured 2026-12-03, spikes/oled, firmware with Verino's WFI
            # delay_ms). Live sessions keep pace themselves (realtime). Under GDB the emulation runs free and
            # Simora follows its clock, so there it stays off: jumps would make steps land later.
            self.cmd("emulation SetAdvanceImmediately true")
        if getattr(self, "adc", False) and getattr(self, "family", "f4") == "f4":   # factory VREFINT reading at 3.3 V (RM0383: VREFINT_CAL at 0x1FFF7A2A)
            self.cmd(f"sysbus WriteWord 0x1FFF7A2A {round(VREFINT_V / 3.3 * 4095)}")
        elif getattr(self, "family", None) == "f7":   # stm32f7xx_ll_adc.h, STM32F767 datasheet: VREFINT_CAL at 0x1FF0F44A, VDDA = 3.3 V
            self.cmd(f"sysbus WriteWord 0x1FF0F44A {round(VREFINT_V / 3.3 * 4095)}")
        elif getattr(self, "family", None) == "h7":   # stm32h7xx_ll_adc.h: VREFINT_CAL at 0x1FF1E860, 16 bits, VDDA = 3.3 V
            self.cmd(f"sysbus WriteWord 0x1FF1E860 {round(VREFINT_V / 3.3 * 65535)}")
        elif getattr(self, "family", None) in ("l4", "g0", "g4"):   # RM0351, RM0444, RM0440: VREFINT_CAL at 0x1FFF75AA, read at VDDA = 3.0 V
            self.cmd(f"sysbus WriteWord 0x1FFF75AA {round(VREFINT_V / 3.0 * 4095)}")
        elif getattr(self, "family", None) == "c0":   # stm32c0xx_ll_adc.h: VREFINT_CAL at 0x1FFF756A, VDDA = 3.0 V
            self.cmd(f"sysbus WriteWord 0x1FFF756A {round(VREFINT_V / 3.0 * 4095)}")
        self._include(POWER_TIME)
        self.cmd('machine LoadPlatformDescriptionFromString "powerTime: Miscellaneous.SimoraPowerTime @ sysbus 0xDFF40000"')
        self.cmd("sysbus.powerTime Attach false 0x400003FC" if self.numicro else "sysbus.powerTime Attach false 0x40000FFC" if self.samd else f"sysbus.powerTime Attach {str(bool(nrf)).lower()}")
        if self.samd:
            self._dac_path.unlink(missing_ok=True)
            self.cmd(f'sysbus.dac Listen "{self._dac_path}"')
        if (self.own or getattr(self, "_clock", None)) and not board.get("mips"):   # the instructions per second follow the clock the firmware sets
            self.cmd(f"sysbus.powerTime Follow {numicro.DMIPS_PER_MHZ if self.numicro else samd21.MIPS_PER_MHZ if self.samd else DMIPS_PER_MHZ[family]} {self.mips}")
            self.cmd(f"sysbus.{'sys' if self.own else 'clockTree'} Speed")
        if functions:
            self._include(FUNCTIONS)
            self.cmd('machine LoadPlatformDescriptionFromString "functions: Miscellaneous.SimoraFunctions @ sysbus 0xDFF30000"')
            self._functions = functions
            self._watch_functions(functions.addresses)
        if family in ("f4", "h7"):
            self._include(FLASH_TELL)
            self.cmd('machine LoadPlatformDescriptionFromString "flashTell: Miscellaneous.SimoraFlashTell @ sysbus 0xDFF50000'
                     + (' { h7: true }' if family == "h7" else "") + '"')
            if family == "f4":   # it warns about every programmed word, which filled the log
                self.cmd("logLevel 3 sysbus.flash_controller")
            self.cmd(f'sysbus.flashTell Attach "{"flashController" if family == "h7" else "flash_controller"}"')
        self.uart_name = board["uart"]
        self._pinned = {}   # UART -> the model in front of it that asks for its pins (UartPins.cs)
        usb = usb_unit(chip) if generated else None
        if usb:   # a computer on the cable of the chip's USB unit; with `uart: usb` its serial port is the console
            self._load_chip_setup()
            if usb[0] == "otg":
                self._include(STM32_OTG)
                self.cmd(f'machine LoadPlatformDescriptionFromString "usb: UART.SimoraStm32Otg @ sysbus {usb[1]:#x} {{ core: {0x4F54310A if family == "l4" else 0x4F54320A if chip.startswith("STM32F446") else 0x4F54281A:#x}; IRQ -> nvic@{usb[2]} }}"')
            if not board.get("lenient"):
                self.cmd(f'sysbus.usb Pins "{usb[3]}"')
        elif board["uart"] == "usb":
            raise EngineError("board.uart: this chip has no USB unit that is modelled")
        if chip and not board.get("lenient"):
            self._strict_stm32(chip, platform.read_text() + ("usb: \n" if usb else ""), [board["uart"], *(f"usart{n}" for n in serials or {})])
        self.cmd(f"sysbus.{self._pinned.get(board['uart'], board['uart'])} CreateFileBackend @{uart_path} true")
        self._include(LINE_TIMES)
        self.cmd('machine LoadPlatformDescriptionFromString "lineTimes: Miscellaneous.SimoraLineTimes @ sysbus 0xDFF10000"')
        self._lines = LineTimes(out / "lines.txt")
        self._time_lines()
        if can:   # the board's CAN controller to services/can.py (CanBridge.cs)
            self._include(CAN_BRIDGE)
            self.cmd('machine LoadPlatformDescriptionFromString "tzcan: CAN.SimoraCanBridge @ sysbus <0x5F000000, +0x10>"')
            self._can_attach = f'sysbus.tzcan Attach "sysbus.{board.get("can", "can1")}" {can.port}'
            self.cmd(self._can_attach)
        self._serials = []
        for n, link in (serials or {}).items():   # USARTn to a model (services/serial.py): Renode serves, it connects
            if (unit := service_uart(board, n)) == board["uart"]:
                raise EngineError(f"{unit} is the console (board.uart): put the service on another UART")
            self._serials.append((unit, link))
            if de := getattr(link, "de", None):   # an RS-485 transceiver between the UART and the service
                port, pin = (ord(de[1]) - 65, de[2:]) if self.numicro else parse(de, "renode")
                self.cmd(f"sysbus.{unit} Transceiver {port} {pin}" if self.numicro else f'sysbus.{unit} Transceiver "{gpio_ref(port)}" {pin}')
                if not self.numicro:   # its hook is not in a snapshot
                    self._watching = [*getattr(self, "_watching", []), f'{unit} Transceiver "{gpio_ref(port)}" {pin}']
            if baud := getattr(link, "baud", None):   # the other side of the line has a rate of its own
                self.cmd(f"sysbus.{unit} OtherRate {baud}")
                self._watching = [*getattr(self, "_watching", []), f"{unit} OtherRate {baud}"]
            self._serial_terminal(unit, link)
        self.now = 0.0

    def _load_chip_setup(self):
        if not getattr(self, "_setup", False):
            self._include(CHIP_SETUP)
            self.cmd('machine LoadPlatformDescriptionFromString "chipSetup: Miscellaneous.SimoraChipSetup @ sysbus 0xDFFD0000"')
            self._setup = True

    def _strict_stm32(self, chip: str, platform: str, uarts: list):
        """What a generated STM32 platform asks of the firmware beyond the buses: unit clocks, UART pins, analog pins."""
        from ..stm32gen import analog_pins, bus_needs, clock_gates
        self._include(CLOCK_GATE)
        self.cmd(f'machine LoadPlatformDescriptionFromString "clockGate: Miscellaneous.SimoraClockGate @ sysbus 0xDFFB0000 '
                 f'{{ units: \\"{clock_gates(chip, platform)}\\" }}"')
        self.cmd("sysbus.clockGate Attach")
        self._watching += ["clockGate Watch"]
        if re.search(r"(?m)^adc1: ", platform):
            self.cmd(f'sysbus.adc1 AnalogPins "{analog_pins(chip, lambda pin: adc_channel(pin, self.family))}"')
        for i, uart in enumerate(uarts):
            needs = dict(n.split(":") for n in bus_needs(chip, uart).split(";") if n)
            if not needs:
                continue
            self._load_chip_setup()
            self._include(UART_PINS)
            self.cmd(f'machine LoadPlatformDescriptionFromString "{uart}Pins: UART.SimoraUartPins @ sysbus {0xDFFA0000 + 16 * i:#x} '
                     f'{{ uart: {uart}; name: \\"{uart}\\" }}"')
            self.cmd(f'sysbus.{uart}Pins Needs ' + " ".join(f'"{s}:{needs[s]}"' if needs.get(s) else '""' for s in ("TX", "RX")))
            self._pinned[uart] = f"{uart}Pins"

    def _time_lines(self):
        self.cmd(f'sysbus.lineTimes Attach sysbus.{self._pinned.get(self.uart_name, self.uart_name)} "{self._lines.path}"')

    def line_times(self) -> list:
        return self._lines.take()

    def _serial_terminal(self, uart: str, link):
        """A server socket terminal on the UART, and the service's link connected to it."""
        port = free_port()
        self.cmd(f'emulation CreateServerSocketTerminal {port} "tz{uart}" false')
        self.cmd(f"connector Connect sysbus.{self._pinned.get(uart, uart)} tz{uart}")
        link.connect(port)

    def _start(self, exe: str, log_path: Path):
        self._log_path, self._log_muted = log_path, False
        self.exe = exe
        self._buf = b""
        # The monitor runs over stdin/stdout pipes. Over its socket (-P) Renode's writer thread busy-polls for
        # 60 ms after every write (SocketServerProvider.MaxReadThreadPoolingTimeMs): measured 0.15 to 0.6 of a
        # core per session (S3-01). SIMORA_RENODE_MONITOR=socket keeps the old way, for debugging.
        self.pipe = os.environ.get("SIMORA_RENODE_MONITOR", "pipe") != "socket"
        if self.pipe:
            self.log = open(log_path, "w")
            warm = POOL.take(exe) if POOL else None
            if warm is None:   # one-off runs too: several may start at the same time (a matrix, two terminals)
                models_ready(exe)
            if warm:   # a Renode already started and at its first prompt (live sessions, S3-02)
                self.proc = warm
            else:
                self.proc = spawn_renode(exe, self.log)
                self.cmd("", timeout=60)   # the first prompt
            self._log_path = log_path
            self.cmd(f"logFile @{log_path} true")   # log messages to renode.log (stdout is the monitor)
            return
        self.port = free_port()
        self.log = open(log_path, "w")
        self.proc = subprocess.Popen([exe, "--disable-gui", "-P", str(self.port)],
                                     stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.time() + 60
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=1)
                break
            except OSError:
                if time.time() > deadline or self.proc.poll() is not None:
                    raise EngineError(f"Renode did not open its monitor port ({exe})")
                time.sleep(0.2)
        self.sock.settimeout(0.2)
        self._negotiate()
        for _ in range(15):   # an empty line wakes the monitor; one sent during telnet negotiation is lost
            try:
                self.cmd("", timeout=2)
                break
            except EngineError:
                if self.proc.poll() is not None:
                    raise
        else:
            raise EngineError("Renode's monitor never showed a prompt")

    def _machine(self, platform, exe: str):
        """mach create + the platform, unless the warm process from the pool made this very machine already."""
        import hashlib
        p = Path(platform)
        if not p.is_absolute() and not p.exists():
            p = Path(exe).resolve().parent / p
        text = p.read_text() if p.exists() else None
        key = hashlib.sha1((text if text is not None else str(platform)).encode()).hexdigest()[:16]
        ready = getattr(self.proc, "simora_platform", None)
        if ready == key:
            self.preloaded_platform = True
        else:
            if ready is not None:   # the warm machine is another board's
                self.cmd('mach rem "simora"')
            self.cmd('mach create "simora"')
            self.cmd(f"machine LoadPlatformDescription @{platform}")
            self.preloaded_platform = False
        if POOL is not None:
            POOL.learn_platform(key, text, str(platform))

    def _include(self, path):
        """include @path once per Renode process: a warm process from the pool may have it already."""
        path = model_file(path)
        done = getattr(self.proc, "simora_included", None)
        if done is None:
            done = self.proc.simora_included = set()
        if str(path) not in done:
            self.cmd(f"include @{path}")
            done.add(str(path))
        if POOL is not None:
            POOL.learn(str(path))

    def _send(self, data: bytes):
        if self.pipe:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        else:
            self.sock.sendall(data)

    def _why_closed(self) -> str:
        """Renode leaves the exception that ended it in <temp>/renode-<pid>-crash/."""
        try:
            self.proc.wait(timeout=2)
            f = max((Path(tempfile.gettempdir()) / f"renode-{self.proc.pid}-crash").iterdir(), key=lambda p: p.stat().st_mtime)
            lines = [x.strip() for x in f.read_text(errors="replace").splitlines()]
            told = [x for x in lines if x and not x.startswith(("at ", "---", "Exception has been thrown", "Inner exception"))]
            return f"Renode ended: {told[0][:300]}"
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return "Renode closed the monitor connection"

    def _recv(self):
        """Bytes from the monitor, b"" when none came within 0.2 s; EngineError when it closed."""
        if self.pipe:
            r, _, _ = select.select([self.proc.stdout], [], [], 0.2)
            if not r:
                return b""
            data = self.proc.stdout.read(65536)
            if data == b"":
                raise EngineError(self._why_closed())
            return data or b""
        try:
            data = self.sock.recv(65536)
        except socket.timeout:
            return b""
        if not data:
            raise EngineError(self._why_closed())
        return data

    def _negotiate(self):
        """Answers the monitor's telnet options: WILL BINARY, DO ECHO, DO SGA, DONT LINEMODE."""
        deadline = time.time() + 5
        while b"\xff\xfc\x22" not in self._buf and time.time() < deadline:
            try:
                self._buf += self.sock.recv(64)
            except socket.timeout:
                pass
        self.sock.sendall(b"\xff\xfb\x00\xff\xfd\x01\xff\xfd\x03\xff\xfe\x22")

    def cmd(self, line: str, timeout: float = 60.0) -> str:
        line = by_links(line)
        if line or not self.pipe or self._buf:
            self._send((line + "\n").encode())
        deadline = time.time() + timeout
        while True:
            text = ANSI.sub(b"", self._buf).decode(errors="replace").replace("\r", "")
            m = PROMPT.search(text)
            if m:
                self._buf = b""
                out = text[: m.start()]
                if line and out.startswith(line):
                    out = out[len(line):]
                out = out.strip()
                if any(e in out for e in ERRORS):
                    raise EngineError(f"{line!r}: {out}")
                return out
            if time.time() > deadline:
                raise EngineError(f"no prompt after {line!r} within {timeout} s")
            data = self._recv()
            self._buf += data
            if not data and self.proc.poll() is not None:
                raise EngineError("Renode exited")
            if not data and line.startswith("emulation RunFor") and (why := self._lost()):   # it would never come back
                raise EngineError(why)

    def _lost(self) -> str:
        """Why Renode gave the machine up: the CPU went where no memory is; "" when it did not."""
        try:
            with open(self._log_path, "rb") as f:
                f.seek(max(0, f.seek(0, 2) - 4000))
                m = re.search(rb"CPU abort \[PC=(0x[0-9A-Fa-f]+)\]: Trying to execute code outside", f.read())
        except OSError:
            return ""
        return f"the firmware ran out of the chip's memory: the CPU jumped to {m[1].decode()}, where there is none (a wrong function pointer or return address); a chip would be in HardFault" if m else ""

    def analog(self, name: str, volts: float):
        unit, ch = self._adc_input(name)
        self.cmd(f"sysbus.adc{unit} SetChannelVoltage {ch} {float(volts):.6f}")
        self._analog_log(name, volts)

    def supply(self, name: str, volts: float):
        """VDD and AVDD (Numicro.cs, Stm32Supply.cs, NrfPower.cs); `name` as of a pin, for what is put back after a power cut."""
        if self.own:
            self.cmd(f"sysbus.sys Supply {float(volts):.6f}")
            return
        if self.family == "nrf52":
            self.cmd(f"sysbus.adc1 Vdd {float(volts):.6f}")
            self.cmd(f"sysbus.clock Supply {float(volts):.6f}")
            return
        if "supply Attach" not in self._watching:
            self._include(STM32_SUPPLY)
            self.cmd(f'machine LoadPlatformDescriptionFromString "supply: Miscellaneous.SimoraStm32Supply @ sysbus 0xDFF00000 {{ family: \\"{self._supply_family}\\" }}"')
            self.cmd("sysbus.supply Attach")
            self._watching.append("supply Attach")
        for unit in re.findall(r"(adc\w*) \(SimoraStm32\w*Adc\)", self.cmd("peripherals")):
            self.cmd(f"sysbus.{unit} Vdda {float(volts):.6f}")   # the boards feed VDDA from VDD
        self.cmd(f"sysbus.supply Supply {float(volts):.6f}")

    def follow(self, name: str, signal, since: float):
        """The pin follows a signal that began at `since` (this engine's time, may be before its start)."""
        unit, ch = self._adc_input(name)
        self._signals = getattr(self, "_signals", None) or tempfile.TemporaryDirectory(prefix="simora-signal-")
        path = Path(self._signals.name) / f"{name.replace('.', '-')}.signal"
        signal.save(path, round(since * 1e9), ch)
        self.cmd(f'sysbus.adc{unit} SetChannelSignal {ch} @{path}')
        self._analog_log(name, signal.mean())

    def _adc_input(self, name: str) -> tuple:
        unit, ch = (imxrt_adc(name) or (1, None)) if getattr(self, "imxrt", False) else (1, adc_channel(name, getattr(self, "family", "f4")))
        if ch is None or not (getattr(self, "imxrt", False) or getattr(self, "adc", False)):
            raise EngineError(f"{name}: no ADC input on this board")
        return unit, ch

    def _analog_log(self, name: str, volts: float):
        """(pin, volts, at_s) put on ADC inputs, for the voltmeter (simora/probe.py)."""
        if not hasattr(self, "analog_events"):
            self.analog_events = []
        self.analog_events.append((name, float(volts), round(getattr(self, "now", 0.0), 9)))

    def arm_wave(self, name: str, f: dict):
        """A DHT-style frame on a pin sensor's pin (PinParts.cs, ArmWave); as QemuEngine.arm_wave."""
        t = " ".join(str(int(f[k])) for k in ("wait_ns", "resp_low_ns", "resp_high_ns", "bit_low_ns", "high0_ns",
                                               "high1_ns", "end_low_ns"))
        self.cmd(f'sysbus.tzpins ArmWave {self.pin_index[name]} {int(f["min_low_ns"])} {t} {f["nbits"]} '
                 f'"{f["bits"]:0{(f["nbits"] + 3) // 4}x}"')

    def arm_echo(self, trig: str, echo: str, e: dict):
        self.cmd(f"sysbus.tzpins ArmEcho {self.pin_index[trig]} {self.pin_index[echo]} {int(e['min_high_ns'])} "
                 f"{int(e['delay_ns'])} {int(e['width_ns'])}")

    def arm_amux(self, slot: int, sel: list, sig: str, volts: list):
        """An analog multiplexer (PinParts.cs, ArmAmux); as QemuEngine.arm_amux. SIG must be an ADC1 input (i.MX RT: ADC1 or 2)."""
        imxrt = getattr(self, "imxrt", False)
        unit, ch = (imxrt_adc(sig) or (1, None)) if imxrt else (1, adc_channel(sig, getattr(self, "family", "f4")))
        if ch is None or not (imxrt or getattr(self, "adc", False)):
            raise EngineError(f"{sig}: no ADC1 input for the analog multiplexer on this board")
        s = ",".join(str(self.pin_index[p]) for p in sel)
        v = ",".join(f"{float(x):.4f}" for x in volts)
        self.cmd(f'sysbus.tzpins ArmAmux {int(slot)} "{s}" "adc{unit}" {ch} "{v}"')

    def arm_keypad(self, slot: int, rows: list, cols: list, pressed: int):
        """A key matrix (PinParts.cs, ArmKeypad); as QemuEngine.arm_keypad."""
        r = ",".join(str(self.pin_index[p]) for p in rows)
        c = ",".join(str(self.pin_index[p]) for p in cols)
        self.cmd(f'sysbus.tzpins ArmKeypad {int(slot)} "{r}" "{c}" {int(pressed)}')

    def arm_shift165(self, sh_ld: str, clk: str, qh: str, data: int):
        """A 74HC165 (PinParts.cs, ArmShift165); as QemuEngine.arm_shift165."""
        self.cmd(f"sysbus.tzpins ArmShift165 {self.pin_index[sh_ld]} {self.pin_index[clk]} {self.pin_index[qh]} {int(data) & 0xFF}")

    def arm_tm1637(self, clk: str, dio: str):
        """A TM1637's ACK on dio (PinParts.cs, ArmTm1637); as QemuEngine.arm_tm1637."""
        self.cmd(f"sysbus.tzpins ArmTm1637 {self.pin_index[clk]} {self.pin_index[dio]}")

    def arm_hx711(self, sck: str, dout: str, h: dict):
        """An HX711 on PD_SCK pin sck (PinParts.cs, ArmHx711); as QemuEngine.arm_hx711."""
        c = [int(x) for x in h["codes"]]
        self.cmd(f"sysbus.tzpins ArmHx711 {self.pin_index[sck]} {self.pin_index[dout]} {int(h['period_ns'])} "
                 f"{int(h['settle_ns'])} {c[0]} {c[1]} {c[2]}")

    def arm_onewire(self, name: str, o: dict):
        self.cmd(f'sysbus.tzpins ArmOneWire {self.pin_index[name]} "{o["rom"].hex()}" {int(o["temp16"])} {o["th"]} '
                 f'{o["tl"]} {o["cfg"]} {"true" if o["strict"] else "false"} "{name}"')

    def _pin_events(self):
        if not self._pins_path.exists():
            return
        with open(self._pins_path) as f:
            f.seek(self._pins_off)
            data = f.read()
        nl = data.rfind("\n")
        if nl < 0:
            return
        self._pins_off += nl + 1
        names = {i: n for n, i in self.pin_index.items()}
        for line in data[: nl + 1].splitlines():
            kind, i, t = line.split()
            (self._waves if kind == "w" else self._violations).append((names[int(i)], float(t)))

    def read_waves(self) -> list:
        """(pin, at_s) of frames that went out since the last call (a DHT answered a start signal)."""
        self._pin_events()
        out, self._waves = self._waves, []
        return out

    def read_violations(self) -> list:
        """(pin, at_s) of strict 1-Wire slots of 15..60 us since the last call."""
        self._pin_events()
        out, self._violations = self._violations, []
        return out

    def line_id(self, name: str) -> str:
        """A pin as a bridge answer names it (SocketI2C/SocketSPI ApplyLines): <GPIO port>:<pin>. Pin sensors'
        pins (PinParts.cs) are not model lines."""
        from ..pins import parse
        port, n = parse(name, "renode")
        return f"{gpio_ref(port)}:{n}"

    def drive_burst(self, name: str, steps: list):
        """Levels at offsets (seconds from now, level): PinParts.cs Burst; the pin must be one of its inputs."""
        if name not in self.pin_index:
            raise EngineError(f"{name}: timed levels need the pin among the pin parts' inputs")
        o = ",".join(str(int(round(dt * 1e9))) for dt, _ in steps)
        lv = "".join("1" if level else "0" for _, level in steps)
        self.cmd(f'sysbus.tzpins Burst {self.pin_index[name]} "{o}" "{lv}"')

    def square(self, name: str, half_s: float):
        """A square wave with half_s between its edges on a pin part's input until the next call; 0 stops it (high). PinParts.cs Square."""
        self.cmd(f"sysbus.tzpins Square {self.pin_index[name]} {int(round(half_s * 1e9))}")

    def drive(self, name: str, level):
        """0 or 1, or a square wave {hz, duty, pulses} (Waves.cs)."""
        from ..pins import parse
        if name in self._wave_pins:
            i = self._wave_pins.index(name)
            self.cmd(f"sysbus.tzwaves Begin {i} {level['hz']:.6f} {level.get('duty', 0.5):.6f} {level.get('pulses', 0)}" if isinstance(level, dict)
                     else f"sysbus.tzwaves Level {i} {'true' if level else 'false'}")
            return
        if name in self.pin_index:   # a pin sensor's pin: its level comes from PinParts.cs
            self.cmd(f"sysbus.tzpins Drive {self.pin_index[name]} {'true' if level else 'false'}")
            return
        port, n = parse(name, "renode")
        self.cmd(f"sysbus.tzpulls Drive \"{gpio_ref(port)}\" {n} {'true' if level else 'false'}" if self._pulls
                 else f"sysbus.{gpio_ref(port)} OnGPIO {n} {'true' if level else 'false'}")

    def driven(self, names) -> set:
        """Those of the pins that the firmware has made outputs (GPIO, PWM or another unit), from the port's registers."""
        from ..pins import parse
        out, regs = set(), {}

        def reg(port, offset):
            if (port, offset) not in regs:
                regs[port, offset] = int(re.search(r"0x[0-9A-Fa-f]+", self.cmd(f"sysbus.{gpio_ref(port)} ReadDoubleWord {offset:#x}")).group(), 16)
            return regs[port, offset]
        for name in names:
            port, n = parse(name, "renode")
            if self.samd:                                           # DIR, or a unit that is not the EIC or an analog one
                on = reg(port, 0) >> n & 1 if not reg(port, 0x40 + n // 4 * 4) >> 8 * (n % 4) & 1 else (reg(port, 0x30 + n // 8 * 4) >> 4 * (n % 8) & 0xF) >= 2
            elif port.startswith("nrf"):                            # DIR
                on = reg(port, 0x14) >> n & 1
            elif port.startswith("rt"):                             # GDIR; a pad of another unit is not seen here
                on = reg(port, 0x4) >> n & 1
            elif getattr(self, "family", "") == "f1":               # CRL, CRH: MODE
                on = reg(port, 4 * (n // 8)) >> 4 * (n % 8) & 3
            else:                                                   # MODER: output or alternate function
                on = (reg(port, 0) >> 2 * n & 3) in ((1, 2, 3) if self.numicro else (1, 2))
            if on:
                out.add(name)
        return out

    def read_dac(self) -> list:
        """New voltages of the DAC output since the last call (SAM D21: PA2): (pin, mV, seconds)."""
        if not getattr(self, "samd", False) or not self._dac_path.exists():
            return []
        with open(self._dac_path) as f:
            f.seek(self._dac_off)
            data = f.read()
        nl = data.rfind("\n") + 1
        self._dac_off += nl
        return [("PA2", int(mv), float(t)) for mv, t in (line.split() for line in data[:nl].splitlines())]

    def read_gpio(self) -> list:
        """New output changes since the last call: (pin, level, seconds)."""
        if not self.watch or not self._gpio_path.exists():
            return []
        with open(self._gpio_path) as f:
            f.seek(self._gpio_off)
            data = f.read()
        nl = data.rfind("\n")
        if nl < 0:
            return []
        self._gpio_off += nl + 1
        out = []
        for line in data[: nl + 1].splitlines():
            i, level, t = line.split()
            out.append((self.watch[int(i)], int(level), float(t)))
        return out

    def run_for(self, seconds: float):
        if getattr(self, "gdb_port", 0) and not getattr(self, "gdb_port_waited", False):
            from .gdbwait import wait_for_client
            wait_for_client(self.gdb_port, lambda: self.proc.poll() is not None)
            self.gdb_port_waited = True
        if getattr(self, "gdb_port", 0):
            self._follow(self.now + seconds)
        else:
            self.cmd(f'emulation RunFor "{seconds:.6f}"', timeout=120)
        self.now += seconds
        self._cap_log()

    # With a debugger the emulation runs free and Simora follows its clock (plan S3-08e). Every RunFor slice
    # end reached Renode's GDB stub as a stop (S05) that GDB had not asked for, so `next` and Ctrl-C broke;
    # its stub is part of the Renode binary, so instead of hiding the pause (as in Simora's QEMU patch) there
    # is no pause. A step then happens up to one poll late (FOLLOW_POLL_S of host time, a few ms of virtual
    # time). While GDB holds the CPU, Renode's virtual time stands still and so does the scenario.
    FOLLOW_POLL_S = 0.002

    def virtual_time(self) -> float:
        out = self.cmd("machine ElapsedVirtualTime")
        m = re.search(r"TimeElapsed = (\d+):(\d+):([\d.]+)", out)
        if not m:
            raise EngineError(f"unexpected answer to ElapsedVirtualTime: {out[:200]!r}")
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

    def _follow(self, target: float):
        if not getattr(self, "_free_running", False):
            # Started right after GDB connects, as the slices were: the debugger has put the CPU in SingleStep
            # mode, so nothing runs before its first continue. (Starting later, after that continue, left
            # GDB's continue without its stop: it returned at once, measured with arm-none-eabi-gdb 8 and 13.)
            self.cmd("start")
            self._free_running = True
        while True:
            t = self.virtual_time()
            if t >= target - 1e-9:
                self.max_overshoot_s = max(getattr(self, "max_overshoot_s", 0.0), t - target)
                return
            if self.proc.poll() is not None:
                raise EngineError(f"Renode exited (code {self.proc.returncode})")
            time.sleep(self.FOLLOW_POLL_S)

    def power_time(self) -> dict | None:
        """Seconds since this engine started in which the CPU idled, slept (STOP) and was off (STANDBY, System OFF): PowerTime.cs."""
        m = re.search(r"power (\d+) (\d+) (\d+)", self.cmd("sysbus.powerTime Read"))
        if not m:
            return None
        run, light, deep = int(m[1]) / 1e6, int(m[2]) / 1e6, int(m[3]) / 1e6
        return {"idle": max(0.0, self.now - run - light - deep), "light": light, "deep": deep}

    def stm32_clock(self) -> dict | None:
        """The clocks an STM32's firmware set, those held longest (ClockTree.cs), and what the scenario says otherwise."""
        if self.own:
            m = re.search(r"(?m)^(\d+) (\d+) (\d+) ([01]) (\d+)\s*$", self.cmd("sysbus.sys Report"))
            hclk, pclk0, pclk1, crystal, hz = map(int, m.groups())
            note = f"the crystal is taken as {hz / 1e6:g} MHz; another on your board: board.hse_hz" if crystal and not self.crystal_told else ""
            if self.samd:
                return {"core_hz": hclk, "apba_hz": pclk0, "apbc_hz": pclk1, **({"crystal_hz": hz} if crystal else {})}
            return {"core_hz": hclk, "pclk0_hz": pclk0, "pclk1_hz": pclk1, **({"crystal_hz": hz} if crystal else {}), **({"note": note} if note else {})}
        m = re.search(r"(?m)^(\d+) (\d+) (\d+) ([01]) (\d+)\s*$", self.cmd("sysbus.clockTree Report")) if getattr(self, "_clock", None) else None
        return clock_report(*map(int, m.groups()), self._clock) if m else None

    def _watch_functions(self, addresses):
        at = [f"{a:x}" for a in sorted(addresses)]
        for i in range(0, len(at), 100):
            self.cmd(f'sysbus.functions Watch "{",".join(at[i:i + 100])}"')

    def code_run(self) -> set:
        """The addresses of `functions` that ran since this engine started (Functions.cs)."""
        m = re.search(r"ran ([0-9a-f,\s]*) end", self.cmd("sysbus.functions Read"))
        if not m:
            raise EngineError("Renode did not tell which functions ran")
        return {int(a, 16) for a in re.sub(r"\s", "", m[1]).split(",") if a}

    def memory(self, at: int, n: int) -> bytes:
        """RAM as it is now, between two slices (simora/stacks.py)."""
        m = re.search(r"bytes ([0-9A-F]+)", self.cmd(f"sysbus.ramFill Read {at:#x} {n}"))
        return bytes.fromhex(m[1]) if m else b""

    def registers(self, at: int, words: int) -> list:
        """Peripheral registers as a debugger reads them (simora/pinscan.py)."""
        return [int(re.search(r"0x([0-9A-Fa-f]+)", self.cmd(f"sysbus ReadDoubleWord {at + 4 * n:#x}"))[1], 16) for n in range(words)]

    def lowest_used(self, low: int, high: int) -> int:
        """The lowest address from `low` on that something has written since power-up; `high`: none (RamFill.cs)."""
        m = re.search(r"lowest (\d+)", self.cmd(f"sysbus.ramFill Lowest {low:#x} {high:#x}"))
        if not m:
            raise EngineError(f"stack: no RAM from {low:#x} to {high:#x}")
        return int(m[1])

    def usb(self, name: str, state: str):
        """The cable of the chip's USB unit (Stm32Otg.cs); `name` as of a pin, for what is put back after a power cut."""
        self.cmd(f"sysbus.usb Cable {USB[::-1].index(state)}")

    def setup_faults(self) -> list:
        """What the last bus transfers lacked in the chip's setup (ChipSetup.cs): [("i2c1", "SCL"), ...], one per bus."""
        path = getattr(self, "_log_path", None)
        try:
            text = Path(path).read_text(errors="replace") if path else ""
        except OSError:
            return []
        found = dict(re.findall(r"chip setup: ([\w.]+) lacks (\w+(?: \w+)*)", text))   # "(5)" behind it: Renode counts a line that repeats
        found.update({u: "clock" for u in re.findall(r"Tried to write a locked peripheral: \w+\.(\w+)(?!.*, value 0x0\b)", text)   # ClockGate.cs; a 0 changes nothing there: Arduino's core clears the ADC before its clock is on
                      if u != "usb" or ("usb" not in found and "USB: the computer resets the bus" not in text)})   # Arduino's start touches the unit before it is on
        found.update({u: f"output {pin}"   # NrfAnalog.cs
                      for u, pin in re.findall(r"(\w+): Simora: PWM on (P\d\.\d+), which is not an output", text)})
        return list(found.items())

    def i2c_nobody(self) -> dict:
        """The I2C addresses that the firmware asked and no part of the board has: {"i2c1": [0x76]} (Nobody() of the I2C units)."""
        try:
            text = Path(self._log_path).read_text(errors="replace")
        except (OSError, TypeError, AttributeError):
            return {}
        return by_bus(re.findall(r"(\w+): nobody at I2C address (0x[0-9A-F]{2})", text))

    def spi_nobody(self) -> dict:
        """{bus: (bytes that no part of the board got, {pin: (bytes while it was low, times it fell for them)})} (SpiNobody.cs)."""
        try:
            text = Path(self._log_path).read_text(errors="replace")
        except (OSError, TypeError, AttributeError):
            return {}
        return spi_lines(text, lambda p: pin_named(p, getattr(self, "imxrt", False)))

    def standstill(self) -> str:
        """The function whose endless loop the CPU has not left for 0.5 s, with interrupts off or in a fault's handler: what an error handler does. "" else."""
        at, cpu = set(), "sysbus.cpu"
        try:
            for _ in range(5):
                self.run_for(0.1)
                at.add(int(self.cmd(f"{cpu} PC").split()[-1], 16))
            if max(at) - min(at) > 8:
                return ""
            masked, exception = int(self.cmd(f"{cpu} PRIMASK").split()[-1], 16) & 1, int(self.cmd("sysbus ReadDoubleWord 0xE000ED04").split()[-1], 16) & 0x1FF   # ICSR.VECTACTIVE
            name = self.cmd(f"sysbus FindSymbolAt {min(at):#x}").strip().splitlines()[-1].split("+")[0].strip()
        except (EngineError, ValueError, IndexError):
            return ""
        return name if masked or exception else ""

    def resets(self) -> int:
        """How often the chip has restarted by itself (watchdog, software reset) since this engine started."""
        try:
            return Path(self._log_path).read_text(errors="replace").count(RESET_MARK)
        except (OSError, TypeError):
            return 0

    def bus_faults(self) -> dict | None:
        """Firmware accesses to addresses where the board has nothing (a bad pointer, an index past an array):
        Renode logs a warning per access. Reads renode.log from where the last call stopped (at most 1 MB);
        returns {"count", "first": {pc, access, address}, "last": ...} over the whole session, or None."""
        path = getattr(self, "_log_path", None)
        if not path:
            return None
        st = getattr(self, "_faults", None)
        if st is None:
            st = self._faults = {"off": 0, "count": 0, "first": None, "last": None}
        try:
            with open(path, "rb") as f:
                f.seek(st["off"])
                data = f.read(1 << 20)
                st["off"] += len(data)
        except OSError:
            return None
        for m in FAULT_RX.finditer(data.decode("utf-8", "replace")):
            hit = {"pc": m.group(1), "access": m.group(2), "address": m.group(3)}
            st["count"] += 1
            st["first"] = st["first"] or hit
            st["last"] = hit
        if not st["count"]:
            return None
        return {"count": st["count"], "first": st["first"], "last": st["last"]}

    def _cap_log(self):
        """Firmware stuck reading unmapped memory makes Renode log a warning per access: measured 1.6 GB in a
        few minutes of one eval run, which filled the disk. Past the cap, keep only errors in renode.log."""
        if self._log_muted or not self._log_path:
            return
        try:
            size = os.path.getsize(self._log_path)
        except OSError:
            return
        if size > LOG_CAP:
            self._log_muted = True
            self.cmd("logLevel 3")
            if tells := "flex_spi2" if getattr(self, "imxrt", False) else FLASH_TELLS.get(getattr(self, "family", None)):
                self.cmd(f"logLevel 1 sysbus.{tells}")   # the flash erases still count (simora/flashwear.py)
            with open(self._log_path, "a") as f:
                f.write(f"\n[simora] renode.log passed {LOG_CAP >> 20} MB: only errors are logged from here on\n")

    def _flash_keep(self):
        if not getattr(self, "_keep", False):
            self._include(FLASH_KEEP)
            self.cmd('machine LoadPlatformDescriptionFromString "flashKeep: Miscellaneous.SimoraFlashKeep @ sysbus 0xDFF90000"')
            self._keep = True

    def set_clock(self, firmware: Path, ms: int):
        """millis() reads `ms` when main() starts, the counters in the firmware's own variables: HAL's uwTick, Verino's g_ms and g_us_off."""
        spaces = "_ZN6verino12_GLOBAL__N_1"
        value = {"uwTick": ms, f"{spaces}4g_msE": ms, f"{spaces}8g_us_offE": ms * 1000}
        at = symbols(firmware, ["main", *value])
        if "main" not in at or len(at) < 2:
            raise EngineError("clock: the firmware has no uwTick (STM32 HAL) and no g_ms (Verino), or no symbols")
        writes = "; ".join(f"self.Bus.WriteDoubleWord({a:#x}, {value[n] % 2**32})" for n, a in at.items() if n != "main")
        # once: a restart of the chip alone begins at 0 again, as on the board
        self.cmd(f'cpu AddHook {at["main"] & ~1:#x} "import sys; sys.simora_clock = getattr(sys, \'simora_clock\', 0) + 1; '
                 f'[{writes.replace("; ", ", ")}] if sys.simora_clock == 1 else None"')

    def hold_bus(self, bus: str, line: int, pulses: int = 9, within: tuple = ()):
        """A part holds SDA low (1, I2cHold.cs) until the firmware has clocked SCL `pulses` times as a GPIO, or SCL (2), or lets go (0).
        within: (address, bytes, us): it holds SCL only after so many bytes of a transfer, for so long (0: until it lets go)."""
        on, pulses = bool(line), 0 if line == 2 else pulses
        needs = self._bus_needs(bus)
        pins = "" if needs or not on else self._bus_pins(bus)
        if not getattr(self, "_hold", False):
            self._include(I2C_HOLD)
            self.cmd('machine LoadPlatformDescriptionFromString "i2cHold: Miscellaneous.SimoraI2cHold @ sysbus 0xDFF80000"')
            self._hold = True
        if not on:
            self.cmd(f'sysbus.i2cHold Release "{bus}"')
        elif needs:
            self.cmd(f'sysbus.i2cHold Hold "{bus}" "{needs}" {pulses}')
        else:
            self.cmd(f'sysbus.i2cHold HoldPins "{bus}" {pins} {pulses}')
        if within:
            self.cmd(f'sysbus.i2cHold Within "{bus}" ' + " ".join(str(n) for n in within))

    def hold_wires(self, pins: dict, line: int, pulses: int = 9):
        """The same for a bus that the firmware drives by hand: SDA (1, until SCL was clocked `pulses` times) or SCL (2) low, or let go (0); PinParts.cs, HoldI2c."""
        self.cmd(f"sysbus.tzpins HoldI2c {self.pin_index[pins['sda']]} {line} {pulses}")

    def _bus_pins(self, bus: str) -> str:
        """Port and pin of SDA, then of SCL, as the firmware has set them up: i.MX RT (the pads' mux registers) and nRF52840 (PSEL)."""
        from .. import imxrtgen

        def word(at: str) -> int:
            return int(re.search(r"0x[0-9A-Fa-f]+", self.cmd(f"sysbus{at}")).group(), 16)
        out = []
        for line, psel in (("sda", 0x50C), ("scl", 0x508)):
            if self.samd:
                from ..samd21 import setup
                pin = next((p for p, use in setup(lambda at: word(f" ReadDoubleWord {at:#x}")).items() if use == f"{bus}.{int(line == 'scl')}".upper()), None)
                if pin is None:
                    raise EngineError(f"fault stuck: no pin is set up as {line.upper()} of {bus} yet")
                out.append(f'"gpioPort{pin[1]}" {pin[2:]}')
                continue
            if self.numicro:
                from ..numicro import signals
                at = line if bus.startswith("i2c") else {"sda": "dat0", "scl": "clk"}[line]   # a USCI's names
                pin = next((f'"gpioPort{p[1]}" {p[2:]}' for p, n in signals()[f"{bus}_{at}".upper()].items()
                            if word(f" ReadDoubleWord {0x40000030 + 8 * (ord(p[1]) - 65) + int(p[2:]) // 8 * 4:#x}") >> 4 * (int(p[2:]) % 8) & 15 == n), None)
                if pin is None:
                    raise EngineError(f"fault stuck: no pin is set up as {line.upper()} of {bus} yet")
                out.append(pin)
                continue
            if getattr(self, "imxrt", False):
                pin = next((f'"gpio{port}" {n}' for mux, mode, port, n in imxrtgen.pads(f"{bus}_{line}")
                            if word(f" ReadDoubleWord {mux:#x}") & 0xF == mode), None)
            else:
                v = word(f".{bus} ReadDoubleWord {psel:#x}")
                pin = None if v >> 31 else f'"gpio{v >> 5 & 1}" {v & 31}'
            if pin is None:
                raise EngineError(f"fault stuck: no pin is set up as {line.upper()} of {bus} yet")
            out.append(pin)
        return " ".join(out)

    def line(self, uart, bytes: list, baud: float, ninth: int = -1):
        """Bytes on an M031's RXD line with their own bit time (Numicro.cs)."""
        for b in bytes:
            self.cmd(f"sysbus.{uart if isinstance(uart, str) else f'uart{uart}'} Put {b} {baud} {ninth}")

    def type(self, data: bytes):
        """To the console UART, as from a serial monitor."""
        for b in data:
            self.cmd(f"sysbus.{self._pinned.get(self.uart_name, self.uart_name)} WriteChar {b}")

    def flash_bytes(self, out: Path) -> dict:
        """The flash as it is now, {address: bytes}, for simora/flashfill.py."""
        self._flash_keep()
        got = {}
        for name, address, size in self._flash:
            path = out / f"flash-now.{name}"
            self.cmd(f"sysbus.flashKeep Save @{path} {address} {size}")
            got[address] = path.read_bytes()
            path.unlink()
        return got

    def cut_power(self, path: Path) -> Path:
        """The process ended, the flash in files: what a new engine takes as `kept`. RAM and every register are gone."""
        if not self._flash:
            raise EngineError("power: this platform has no flash region that Simora knows")
        at_erase, self._at_erase = getattr(self, "_at_erase", None), None
        if at_erase and Path(f"{at_erase}.{self._flash[0][0]}").exists():   # saved at the erase itself
            for name, _, _ in self._flash:
                os.replace(f"{at_erase}.{name}", f"{path}.{name}")
        else:
            self._flash_keep()
            for name, address, size in self._flash:
                self.cmd(f"sysbus.flashKeep Save @{path}.{name} {address} {size}")
        self.close()
        return path

    def arm_erase(self, path: Path, n: int):
        """The next cut_power gives the flash as it was at the end of the n-th erase from now."""
        self._flash_keep()
        self._at_erase = path
        self.cmd(f"sysbus.flashKeep At {n}")
        for name, address, size in self._flash:
            Path(f"{path}.{name}").unlink(missing_ok=True)
            self.cmd(f"sysbus.flashKeep Region @{path}.{name} {address} {size}")

    def hibernate(self, path: Path):
        """S3-02: the emulation to a snapshot file (Renode Save) and the Renode process ended, so a paused
        session holds no engine. The device models keep running in Simora's process (their servers still listen)."""
        link_folder(path)
        self.cmd(f"Save @{path}", timeout=300)
        self._hibernated_includes = sorted(getattr(self.proc, "simora_included", set()))
        self.close()

    def wake(self, path: Path, uart_path: Path):
        """A new Renode with the same C# models, the snapshot loaded; the bridges connect to the models again.
        The UART's file backend is not part of the snapshot: it goes to a new file (uart_path)."""
        self._start(self.exe, Path(self.log.name))
        done = self.proc.simora_included = getattr(self.proc, "simora_included", set())
        for inc in self._hibernated_includes:
            if inc not in done:
                self.cmd(f"include @{inc}")
                done.add(inc)
        self.proc.simora_platform = None
        self.cmd(f"Load @{path}", timeout=300)
        if not getattr(self, "gdb_port", 0) and os.environ.get("SIMORA_ADVANCE_IMMEDIATELY", "1") != "0":   # as in __init__
            self.cmd("emulation SetAdvanceImmediately true")
        self.cmd('mach set "simora"')
        self.cmd(self._reset)   # macros and hooks are not in the snapshot
        # The monitor runs the macro for machines it saw being made, not for a loaded one
        self.cmd('python "monitor.Machine.MachineReset += lambda m: monitor.Parse(\'runMacro $reset\')"')
        for model in getattr(self, "_watching", []):
            self.cmd(f"sysbus.{model}")
        if getattr(self, "_functions", None):   # what ran is in the snapshot
            self._watch_functions(self._functions.addresses - self.code_run())
        self.cmd(f"sysbus.{self._pinned.get(self.uart_name, self.uart_name)} CreateFileBackend @{uart_path} true")
        self._time_lines()
        if getattr(self, "_can_attach", None):   # CanBridge.cs keeps its socket out of the snapshot
            self.cmd(self._can_attach)
        for uart, link in getattr(self, "_serials", []):   # terminals are not in the snapshot: new ones
            self._serial_terminal(uart, link)
        # An interrupt raised from outside before a loaded machine has run at all left its CPU in WFI for good (measured 2027-01-01,
        # a pin of the EXTI): let it run one microsecond first.
        self.cmd('emulation RunFor "0.000001"')

    def close(self):
        try:
            self._send(b"quit\n")
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        self.log.close()
        # Renode 1.17 (.NET) keeps a per-process temp folder (compiled C# peripherals; ~100 MB when it was
        # killed mid-start) and does not remove it: drop the one of this process.
        shutil.rmtree(Path(tempfile.gettempdir()) / f"renode-{self.proc.pid}", ignore_errors=True)


VREFINT_V = 1.21   # the model's VREFINT (Stm32F4Adc.cs)


def clock_report(core: int, apb1: int, apb2: int, crystal: int, crystal_hz: int, told: dict) -> dict:
    """The report's `clock`: what the firmware set, and `note` where the scenario or a guess stands against it, or a key of the scenario says what needs no saying."""
    out = {"core_hz": core, "timer_hz": apb1, "timer_hz_apb2": apb2, **({"crystal_hz": crystal_hz} if crystal else {})}
    says = {"systick_hz": (told.get("systick_hz"), core), "timer_hz": (told.get("timer_hz"), apb1),
            "timer_hz_apb2": (told.get("timer_hz_apb2") or told.get("timer_hz"), apb2)}
    wrong = [f"{k} {hz / 1e6:g} MHz, the firmware set {is_ / 1e6:g} MHz" for k, (hz, is_) in says.items() if hz and abs(hz - is_) > 0.01 * is_]
    guess = f"the crystal is taken as {crystal_hz / 1e6:g} MHz; another on your board: board.hse_hz" if crystal and not told.get("hse_hz") else ""
    if wrong:
        out["note"] = "; ".join(["the scenario says " + ", ".join(wrong), *([guess] if guess else [])])
    elif keys := [k for k in says if told.get(k)]:
        out["note"] = f"board: {' and '.join(keys)}: the firmware sets the same; without {'them' if len(keys) > 1 else 'it'} a wrong clock setup would show"
    elif guess:
        out["note"] = guess
    return out


def timed_uarts(text: str, board: dict, family: str | None = None) -> str:
    """Simora's UART (Stm32Uart.cs) in place of Renode's two STM32 ones, which send without time and lose nothing. The clock is what the firmware's
    BRR divides: ClockTree.cs keeps it where it knows the chip; until then, and elsewhere (the L151), `uart_hz` or `systick_hz` of the board."""
    hz = int(board.get("uart_hz") or board.get("systick_hz") or 180_000_000)
    clock = lambda m, more: (m[1], more if "frequency:" in m[3] else f"    frequency: {hz}\n" + more, m[3])   # noqa: E731
    block = r"(?m)^((?:lp)?us?art\d+: UART\.)(%s @ (?:\{[^}]*\}|[^\n]*)\n)((?:[ \t]+\S[^\n]*\n)*)"

    def put(m, more):
        at, (head, lines, rest) = re.search(r"sysbus <?(0x\w+)", m[2])[1], clock(m, more)
        return f"{head}SimoraStm32Uart @ sysbus {at}\n{lines}{rest}"
    text = re.sub(block % "STM32_UART", lambda m: put(m, "    old: true\n"), text)
    fifo = {"h7": 16, "g0": 8, "c0": 8, "g4": 8}.get(family)   # RM0433 48.3, RM0444 33.3, RM0490 27.3, RM0440 37.3
    return re.sub(block % "STM32F7_USART", lambda m: put(m, f"    fifo: {fifo}\n" if fifo else ""), text)


def flash_image(firmware, out: Path) -> tuple[Path, int | None]:
    """An i.MX RT1064 image that runs from its flash: (a copy that Renode loads right, the address of its vector table), or (the same file,
    None) for an image in RAM. An image with the boot ROM's header (image vector table at 0x1000: tag 0xD1, then the entry; reference manual
    IMXRT1064RM 9.7.1) names the table itself, as Zephyr's does; else NXP's linker script puts it first in flash. Renode would take the lowest address of all, which
    is the code copied to the ITCM. Renode also writes the zeros of .bss at its load address, over that code: the copy has no such zeros
    (the start-up code clears .bss itself)."""
    elf = bytearray(Path(firmware).read_bytes())
    if elf[:5] != b"\x7fELF\x01":
        return firmware, None
    phoff, (size, count) = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<HH", elf, 42)
    vectors = entry = None
    for at in range(phoff, phoff + size * count, size):
        kind, offset, virt, load, stored = struct.unpack_from("<5I", elf, at)
        if kind != 1 or not 0x70000000 <= load < 0x80000000:
            continue
        struct.pack_into("<I", elf, at + 20, stored)
        if load <= 0x70001000 and load + stored >= 0x70001008 and elf[offset + 0x70001000 - load] == 0xD1:
            entry = struct.unpack_from("<I", elf, offset + 0x70001004 - load)[0]
        if stored and virt == load:
            vectors = min(vectors or load, load)
    if vectors is None:
        return firmware, None
    copy = out / "flash-image.elf"
    copy.write_bytes(elf)
    return copy, entry if entry and not entry & 0x7F else vectors


def without_ram_zeros(firmware, out: Path):
    """The firmware, or a copy without the segments that are only a place in RAM (load address in RAM, no bytes in the file: .noinit, the heap and
    stack of ST's linker scripts). Renode writes zeros there at every load, also at a software reset; a chip's RAM keeps what it had.
    And without the ELF's own header in the flash: a linker script whose first section is not at the start of a 64 KB page (the SAMD21's 0x2000, behind
    the bootloader) makes a segment from the file's first byte, while the tools that write a chip take the sections."""
    elf = bytearray(Path(firmware).read_bytes())
    if elf[:5] != b"\x7fELF\x01":
        return firmware
    phoff, (size, count) = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<HH", elf, 42)
    shoff, (shsize, shcount) = struct.unpack_from("<I", elf, 32)[0], struct.unpack_from("<HH", elf, 46)
    heads = [struct.unpack_from("<6I", elf, at) for at in range(shoff, shoff + shsize * shcount, shsize)] if shoff else []
    sections = [offset for _, kind, flags, _, offset, length in heads if flags & 2 and length and kind != 8]   # what is loaded, by its place in the file
    found = False
    for at in range(phoff, phoff + size * count, size):
        kind, _, _, load, stored, length = struct.unpack_from("<6I", elf, at)
        if kind == 1 and length and not stored and (0x20000000 <= load < 0x40000000 or 0x10000000 <= load < 0x10100000):
            struct.pack_into("<I", elf, at, 0)   # PT_NULL
            found = True
        elif kind == 1 and struct.unpack_from("<I", elf, at + 4)[0] == 0 and (skip := min((s for s in sections if s < stored), default=0)):
            struct.pack_into("<5I", elf, at + 4, skip, *(struct.unpack_from("<I", elf, at + n)[0] + skip for n in (8, 12)), stored - skip, length - skip)
            found = True
    if not found:
        return firmware
    copy = out / "no-ram-zeros.elf"
    copy.write_bytes(elf)
    return copy


def vectors_in_flash(firmware, flash: list) -> int | None:
    """The address of the vector table, the lowest that is loaded, when every byte of the ELF is for one of the flash memories [(name, address, size)]; else None."""
    elf = Path(firmware).read_bytes()
    if elf[:5] != b"\x7fELF\x01":
        return None
    phoff, (size, count) = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<HH", elf, 42)
    heads = [struct.unpack_from("<6I", elf, at) for at in range(phoff, phoff + size * count, size)]
    loads = [(load, stored) for kind, _, _, load, stored, _ in heads if kind == 1 and stored]
    ranges = [(int(a, 16), int(a, 16) + int(n, 16)) for _, a, n in flash]
    return min(a for a, _ in loads) if loads and all(any(lo <= a and a + n <= hi for lo, hi in ranges) for a, n in loads) else None


def platform_copy(text: str, name: str, board: dict) -> str:
    """The board's platform file with Simora's models and clocks put in."""
    if "imxrt" in name:   # an interrupt output for each half of a GPIO (ImxrtGpio.cs)
        text = text.replace("GPIOPort.IMXRT_GPIO @", "GPIOPort.SimoraImxrtGpio @").replace("UART.NXP_LPUART @", "UART.SimoraImxrtLpuart @")
        text = text.replace("flex_spi2: SPI.IMXRT_FlexSPI @ sysbus 0x402A4000", "flex_spi2: SPI.SimoraImxrtFlexSpi @ sysbus 0x402A4000")
    if name == "stm32h743.repl":
        text = text.replace("frequency: 250000000\n", f"frequency: {int(board.get('timer_hz') or 200000000)}\n")   # the timers
        text = re.sub(r"(?m)^(nvic: .*\n)(?!\s+systickFrequency)", r"\g<1>    systickFrequency: 400000000\n", text)
        text = re.sub(r"(?m)^rcc: Miscellaneous\.STM32H7_RCC @ sysbus 0x58024400\n[ \t]+systick: nvic\n", "rcc: Miscellaneous.SimoraStm32H7Rcc @ sysbus 0x58024400\n", text)
        text = re.sub(r";\n[ \t]+rcc RegistrationPeripheralAlias\.\w+(?=[;\n])", "", text)
        text += '\nsysbus:\n    init add:\n        Tag <0x5C001000, 0x5C001003> "DBGMCU_IDC" 0x20036450\n'   # STM32H743 revision V: the HAL chooses by it
        text = re.sub(r"(?ms)^pwr: Python\.PythonPeripheral @ sysbus 0x58024800\n.*?^'''\n", "pwr: Miscellaneous.SimoraStm32H7Pwr @ sysbus 0x58024800\n", text)
        text = text.replace("    WakeupIRQ -> exti@19\n", "    WakeupIRQ -> exti@19 | pwr@1\n")
        text = text.replace("    0 -> syscfg#0@0 | ", "    0 -> syscfg#0@0 | pwr@0 | ")   # WKUP1
        text = text.replace("    numberOfOutputLines: 25\n    [0-4] -> nvic@[6-10]\n", "    numberOfOutputLines: 25\n    [0-4] -> nvic@[6-10]\n    16 -> nvic@1\n")   # PVD
        # External memories: none on a Nucleo, and firmware that reads one must not find RAM (Simora's own helpers sit at 0xDFF...).
        text = re.sub(r"(?m)^(?:sdramBank[12]|externalFlash|sramBank[12]): Memory\.MappedMemory @ .*\n[ \t]+size: .*\n", "", text)
        text = re.sub(r"(?m)^spi4: SPI\.STM32H7_SPI @ \{\n(?:[ \t]+.*\n)*?[ \t]+\}\n(?:[ \t]+.*\n)*", "", text)
        text = re.sub(r'(?m)^[ \t]+Tag <0x40(?:013000|003800|003C00|015000), .*\n', "", text)
        text = re.sub(r"(?m)^fdcan([12]): CAN\.MCAN @", r"can\1: CAN.MCAN @", text)   # the names CanBridge.cs looks for
        text += "".join(f"\nspi{n}: SPI.SimoraStm32H7Spi @ sysbus {at:#x}\n    fifo: {fifo}\n    IRQ -> nvic@{irq}\n" for n, at, fifo, irq in
                        ((1, 0x40013000, 16, 35), (2, 0x40003800, 16, 36), (3, 0x40003C00, 16, 51), (4, 0x40013400, 8, 84), (5, 0x40015000, 8, 85)))
        text = re.sub(r"(?m)^adc(?:3|M1S2): Analog\.STM32H7_ADC @ \{\n(?:[ \t]+.*\n)*?[ \t]+\}\n(?:[ \t]+.*\n)*", "", text)
        text += ("\nadc1: Analog.SimoraStm32Adc @ sysbus 0x40022000\n    layout: \"h7\"\n    IRQ -> nvic@18\n    DmaRequest -> dma1@100 | dma2@100\n"
                 f"    TimerHz: {int(board.get('timer_hz') or 200000000)}\n"
                 "\nadc3: Analog.SimoraStm32Adc @ sysbus 0x58026000\n    layout: \"h7-3\"\n    IRQ -> nvic@127\n")
        text = text.replace("DMA.STM32DMA @", "DMA.SimoraStm32F4Dma @").replace("I2C.STM32F7_I2C @", "I2C.SimoraStm32I2cV2 @")
        text = text.replace("watchdog: Timers.STM32_IndependentWatchdog @ sysbus 0x58004800\n    frequency: 56000\n",
                            "iwdg: Timers.SimoraStm32Iwdg @ sysbus 0x58004800\n    frequency: 32000\n    h7: true\n")
    if name == "stm32f767.repl":   # the F7's DMA is the F4's (RM0410 / RM0383): Simora's model
        text = text.replace("DMA.STM32DMA @", "DMA.SimoraStm32F4Dma @")
        text = re.sub(r"(?m)^pwrCr1: Python.*\n(?:    .*\n)*\n?^pwrCsr1: Python.*\n(?:    .*\n)*",
                      "pwr: Miscellaneous.SimoraStm32F4Pwr @ sysbus 0x40007000\n    f7: true\n", text)
        text = text.replace("    AlarmIRQ -> nvic@41\n", "    AlarmIRQ -> exti@17\n    WakeupIRQ -> exti@22 | pwr@1\n")   # RM0410: EXTI lines
        text = text.replace("    [0-4] -> nvic@[6-10]\n", "    [0-4] -> nvic@[6-10]\n    16 -> nvic@1\n    17 -> nvic@41\n    22 -> nvic@3\n")
        text = text.replace("    0 -> syscfg#0@0 | ", "    0 -> syscfg#0@0 | pwr@0 | ")   # WKUP1
        text = text.replace("flash_regs: Memory.MappedMemory @ sysbus 0x40023C00\n    size: 0x400\n",
                            "flash_regs: Miscellaneous.SimoraStm32Flash @ sysbus 0x40023C00\n    layout: \"f7\"\n")
        text += ("\nadc1: Analog.SimoraStm32F4Adc @ sysbus 0x40012000\n    IRQ -> nvic@18\n    DmaRequest -> dma1@100 | dma2@100\n"
                 f"    TimerHz: {int(board.get('timer_hz') or 108000000)}\n"
                 "\niwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000\n    frequency: 32000\n"   # RM0410: LSI 32 kHz, CSR as on the F4
                 "\nfactory: Memory.MappedMemory @ sysbus 0x1FF00000\n    size: 0x10000\n")   # system memory with the calibration words
    if name in ("stm32f4.repl", "stm32f103.repl"):   # Simora's I2C v1 master: byte-wise reads, read-address NACK
        text = text.replace("I2C.STM32F1_I2C @", "I2C.SimoraStm32I2c @")
    if name in ("stm32g0.repl", "stm32f767.repl"):   # Simora's I2C v2 master: a device may refuse its address
        text = text.replace("I2C.STM32F7_I2C @", "I2C.SimoraStm32I2cV2 @")
    if name == "stm32f4.repl":
        text = text.replace("DMA.STM32DMA", "DMA.SimoraStm32F4Dma")
        text = text.replace("Miscellaneous.STM32_PWR @", "Miscellaneous.SimoraStm32F4Pwr @")
        text = re.sub(r"iwdg: Timers\.STM32_IndependentWatchdog @ sysbus 0x40003000\n([ \t]+\w+:.*\n)*",
                      "iwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000\n    frequency: 32000\n", text)
    if name in ("stm32g0.repl", "stm32f103.repl"):   # EXTI line 16: the PVD
        text = re.sub(r"(?m)^(    \[0(?:, 1|-4)\] -> nvic.*\n)", r"\1    16 -> nvic@1\n", text, count=1)
    if name == "stm32g0.repl":
        text = re.sub(r"exti: IRQControllers\.STM32F4_EXTI @ sysbus 0x40021800\n(\s+\w+:.*\n)*",
                      "exti: IRQControllers.SimoraStm32G0Exti @ sysbus 0x40021800\n", text)
        text = re.sub(r"iwdg: Timers\.STM32_IndependentWatchdog @ sysbus 0x40003000\n([ \t]+\w+:.*\n)*",
                      "iwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000\n    frequency: 32000\n    g0: true\n", text)
        text = re.sub(r"rcc: Python\.PythonPeripheral @ sysbus 0x40021000\n.*?\n'''\n",
                      "rcc: Miscellaneous.SimoraStm32G0Rcc @ sysbus 0x40021000\n", text, flags=re.S)
        lines, port = [], None
        for line in text.splitlines():
            m = re.match(r"gpioPort([A-F]):", line)
            if m:
                port = ord(m.group(1)) - ord("A")
            elif not line.startswith((" ", "\t")):
                port = None
            if port is not None and re.fullmatch(r"\s+\[0-15\] -> exti@\[0-15\]\s*", line):
                b = G0_GPIO_BASE + 16 * port
                line = f"    [0-15] -> exti@[{b}-{b + 15}]"
            elif port is not None and (m := re.fullmatch(r"(\s+)(\d+) -> (.+?)\s*", line)):
                # A later block's connection of a pin (timer inputs) replaces the earlier one: keep EXTI on it.
                line = f"{m.group(1)}{m.group(2)} -> {m.group(3)} | exti@{G0_GPIO_BASE + 16 * port + int(m.group(2))}"
            lines.append(line)
        text = "\n".join(lines) + "\n"
    if name == "nrf52840.repl":
        text = text.replace("nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n", "nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n    priorityMask: 0xE0\n")   # 3 priority bits (PS 4.1); FreeRTOS checks
        # The SVD download goes (no network here), and the FICR tags (Simora's model below).
        text = re.sub(r"(?m)^sysbus:\n\s+init:\n(?:[ \t]+\S.*\n)*", "", text)
        # Simora's serial units (UART, I2C and SPI, with and without DMA), POWER with CLOCK, flash controller, FICR and UICR
        text = re.sub(r"(?m)^(uart[01]|twi[01]|spi2|clock): .*\n(?:[ \t]+\S.*\n)*", "", text)
        text = text.replace("Miscellaneous.NRF52840_PPI @", "Miscellaneous.SimoraNrfPpi @").replace("Timers.NRF52840_Timer @", "Timers.SimoraNrfTimer @").replace("Timers.NRF52840_RTC @", "Timers.SimoraNrfRtc @")
        text += NRF52840_UNITS
        text = re.sub(r"(?m)^(nvic: .*\n)(?!\s+systickFrequency)", r"\g<1>    systickFrequency: 64000000\n", text)   # the CPU clock
    if name == "stm32f103.repl":
        # The platform downloads an SVD file at start-up (no network here) and only tags RCC_CR: Simora's RCC
        # and IWDG instead, the two SPI units it leaves out (the F4 SPI model: the F1 SPI has the same registers)
        # and a flash interface that keeps what is written.
        text = re.sub(r"(?ms)^sysbus:\n\s+init:\n.*?(?=^\S|\Z)", "", text)
        # The HAL sets PLLON, HSEON and others through the bit-band alias: map it (the platform has none), with
        # SRAM cut to 64 KiB so the SRAM alias at 0x22000000 does not overlap it.
        text = re.sub(r"(?m)^(sram: Memory\.MappedMemory @ sysbus 0x20000000\n\s+size: )0x10000000", r"\g<1>0x10000", text)
        text += ("\nrcc: Miscellaneous.SimoraStm32F1Rcc @ sysbus 0x40021000\n"
                 "\niwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000\n    frequency: 40000\n    f1: true\n"
                 "\nspi1: SPI.STM32SPI @ sysbus 0x40013000\n    series: STM32Series.F4\n    IRQ -> nvic@35\n"
                 "\nspi2: SPI.STM32SPI @ sysbus 0x40003800\n    series: STM32Series.F4\n    IRQ -> nvic@36\n"
                 # FLASH_ACR must read back the wait states, or HAL_RCC_ClockConfig fails and SYSCLK stays at 8 MHz
                 "\nflashCtrl: Memory.MappedMemory @ sysbus 0x40022000\n    size: 0x400\n"
                 "\nbitbandPeripherals: Miscellaneous.BitBanding @ sysbus <0x42000000, +0x2000000>\n"
                 "    peripheralBase: 0x40000000\n"
                 "\nbitbandSram: Miscellaneous.BitBanding @ sysbus <0x22000000, +0x200000>\n    peripheralBase: 0x20000000\n")
    if board.get("timer_hz_apb2"):   # the timers of APB2 (F7: 0x40010000 to 0x40014FFF) first
        text = re.sub(r"(?m)^(timer\d+: Timers\.\w+ @ sysbus <?0x4001\w+[^\n]*\n(?:[ \t]+[^\n]*\n)*?[ \t]+frequency: )10000000$",
                      rf"\g<1>{int(board['timer_hz_apb2'])}", text)
    if board.get("timer_hz"):
        # Renode's platform files fix the timer clock (stm32f4.repl: 10 MHz). It must be given when the timers
        # are created: setting Frequency later moves the period but not the compare channels (wrong duty).
        text = re.sub(r"(?m)^(\s+frequency:\s*)10000000\s*$", rf"\g<1>{int(board['timer_hz'])}", text)
    if board.get("systick_hz"):
        # The SysTick clock is fixed too (stm32g0.repl: 72 MHz); HAL_GetTick follows it, so it must match the
        # core clock the firmware runs at (G0 after reset: HSI 16 MHz; L1: MSI 2.097 MHz).
        text = re.sub(r"(?m)^(\s+systickFrequency:\s*)\d+\s*$", rf"\g<1>{int(board['systick_hz'])}", text)
    return text


# Units 0 and 1 are I2C or SPI by their ENABLE register (one address, one interrupt), 2 and 3 SPI only (NrfSerial.cs).
NRF52840_UNITS = "\n" + "".join(
    f"spi{n}: SPI.SimoraNrfSpiBus @ sysbus {0xDFFE0000 + 0x1000 * n:#x}\n\n"
    f"{unit}: I2C.SimoraNrfSerial @ sysbus {at:#x}\n    spi: spi{n}\n    {opts}\n    -> nvic@{irq}\n\n"
    for n, unit, at, irq, opts in ((0, "i2c0", 0x40003000, 3, "twi: true"), (1, "i2c1", 0x40004000, 4, "twi: true"),
                                   (2, "serial2", 0x40023000, 35, "twi: false"),
                                   (3, "serial3", 0x4002F000, 47, "twi: false\n    fast: true"))) + (
    "uart0: UART.SimoraNrfUart @ sysbus 0x40002000\n    -> nvic@2\n\n"
    "uart1: UART.SimoraNrfUart @ sysbus 0x40028000\n    plain: false\n    -> nvic@40\n\n"
    "adc1: Analog.SimoraNrfSaadc @ sysbus 0x40007000\n    -> nvic@7\n\n"
    "qdec: Timers.SimoraNrfQdec @ sysbus 0x40012000\n    port0: gpio0\n    port1: gpio1\n    -> nvic@18\n\n"
    + "".join(f"pwm{n}: Timers.SimoraNrfPwm @ sysbus {at:#x}\n    -> nvic@{irq}\n\n"
              for n, at, irq in ((0, 0x4001C000, 28), (1, 0x40021000, 33), (2, 0x40022000, 34), (3, 0x4002D000, 45))) +
    "clock: Miscellaneous.SimoraNrfPower @ sysbus 0x40000000\n    -> nvic@0\n\n"
    "nvmc: Miscellaneous.SimoraNrfNvmc @ sysbus 0x4001E000\n\n"
    "ficr: Miscellaneous.SimoraNrfInfo @ sysbus 0x10000000\n")


# L4 (STM32L476) ADC1 input of a pin: RM0351 / datasheet alternate-function table (single-ended, ADC1).
L4_ADC = {"PA0": 5, "PA1": 6, "PA2": 7, "PA3": 8, "PA4": 9, "PA5": 10, "PA6": 11, "PA7": 12, "PB0": 15, "PB1": 16,
          "PC0": 1, "PC1": 2, "PC2": 3, "PC3": 4, "PC4": 13, "PC5": 14}
# G4 (STM32G474) ADC1 inputs, from stm32-data's pin list (PA4-PA7 are on ADC2, which is not modelled).
G4_ADC = {"PA0": 1, "PA1": 2, "PA2": 3, "PA3": 4, "PB0": 15, "PB1": 12, "PB11": 14, "PB12": 11, "PB14": 5,
          "PC0": 6, "PC1": 7, "PC2": 8, "PC3": 9, "PF0": 10}
# C0 (STM32C071) ADC1 inputs, from stm32-data's pin list.
C0_ADC = {**{f"PA{n}": n for n in range(9)}, "PA13": 13, "PA14": 14, "PB0": 17, "PB1": 18, "PB2": 19, "PB10": 20, "PB11": 21,
          "PB12": 22, "PC4": 11, "PC5": 12}


# i.MX RT1062/1064 pad to FlexPWM output: GPIO<n>_IO<bit> -> (module, submodule, "A"|"B"). Source: Teensy 4 core,
# teensy4/pwm.c (pwm_pin_info, RT1062, pad names in its comments; pad to GPIO: AD_B0_n = GPIO1_IOn, AD_B1_n =
# GPIO1_IO(16+n), B0_n = GPIO2_IOn, B1_n = GPIO2_IO(16+n), SD_B0_n = GPIO3_IO(12+n), EMC_n = GPIO4_IOn for n < 32,
# EMC_32 = GPIO3_IO18), and NXP's RT1064 pin data, which agrees (Verino's chipdata/nxp/mimxrt1064/pads.yaml). The X channel is not modelled.
IMXRT_PWM = {"GPIO4_IO04": (4, 2, "A"), "GPIO4_IO05": (4, 2, "B"), "GPIO4_IO06": (2, 0, "A"), "GPIO4_IO08": (2, 1, "A"),
             "GPIO2_IO10": (2, 2, "A"), "GPIO2_IO17": (1, 3, "B"), "GPIO2_IO16": (1, 3, "A"), "GPIO2_IO11": (2, 2, "B"),
             "GPIO1_IO24": (4, 0, "A"), "GPIO1_IO25": (4, 1, "A"), "GPIO3_IO18": (3, 1, "B"), "GPIO4_IO31": (3, 1, "A"),
             "GPIO4_IO07": (2, 0, "B"), "GPIO3_IO12": (1, 0, "A"), "GPIO3_IO13": (1, 0, "B"), "GPIO3_IO14": (1, 1, "A"),
             "GPIO3_IO15": (1, 1, "B"), "GPIO3_IO16": (1, 2, "A"), "GPIO3_IO17": (1, 2, "B"),
             "GPIO1_IO09": (2, 3, "A"), "GPIO1_IO10": (1, 3, "A"), "GPIO1_IO11": (1, 3, "B")}


# i.MX RT1062/1064 pad to ADC input: GPIO1_IO<n> -> (ADC unit, channel). Source: Teensy 4 core, teensy4/analog.c
# (RT1062), see src/backends/mcuxpresso.cpp in Verino; NXP's RT1064 pin data agrees.
IMXRT_ADC = {12: (1, 1), 13: (1, 2), 16: (1, 5), 17: (1, 6), 18: (1, 7), 19: (1, 8), 20: (1, 9), 21: (1, 10),
             22: (1, 11), 23: (1, 12), 24: (1, 13), 25: (1, 14), 26: (1, 15), 27: (1, 0),
             28: (2, 1), 29: (2, 2), 30: (2, 3), 31: (2, 4)}


def imxrt_adc(pin: str):
    m = re.fullmatch(r"GPIO1_IO(\d{1,2})", pin)
    return IMXRT_ADC.get(int(m.group(1))) if m else None


# nRF52840 port 0 pin to AIN input (Product Specification v1.1, pin assignments)
NRF52_AIN = {2: 0, 3: 1, 4: 2, 5: 3, 28: 4, 29: 5, 30: 6, 31: 7}


# STM32H743 (stm32-data, ADC1 positive inputs INP2 to INP19)
H7_ADC = {"PA0": 16, "PA1": 17, "PA2": 14, "PA3": 15, "PA4": 18, "PA5": 19, "PA6": 3, "PA7": 7, "PB0": 9, "PB1": 5, "PC0": 10, "PC1": 11,
          "PC4": 4, "PC5": 8, "PF11": 2, "PF12": 6}


def adc_channel(pin: str, family: str = "f4"):
    """ADC1 channel of a pin name, or None. F4 and F1: PA0-7 -> 0-7, PB0-1 -> 8-9, PC0-5 -> 10-15; L4: L4_ADC; G4: G4_ADC; C0: C0_ADC."""
    if family == "m031":   # ADC_CH0 to CH15 are PB0 to PB15; 16 and 17: inputs of the comparators only
        return {"PA10": 16, "PA11": 17}.get(pin, int(pin[2:]) if re.fullmatch(r"PB(\d|1[0-5])", pin) else None)
    if family == "samd21":
        from ..samd21 import adc_channel as ain
        return ain(pin)
    if family == "l4":
        return L4_ADC.get(pin)
    if family == "g4":
        return G4_ADC.get(pin)
    if family == "h7":
        return H7_ADC.get(pin)
    if family == "c0":
        return C0_ADC.get(pin)
    if family == "nrf52":
        from ..pins import parse
        port, n = parse(pin, "renode") or (None, 0)
        return NRF52_AIN.get(n) if port == "nrf0" else None
    if family == "g0":   # STM32G071 (DS12232, pin table)
        return {"PB0": 8, "PB1": 9, "PB2": 10, "PB7": 11, "PB10": 11, "PB11": 15, "PB12": 16, "PC4": 17, "PC5": 18}.get(pin, int(pin[2:]) if re.fullmatch(r"PA[0-7]", pin) else None)
    m = re.fullmatch(r"P([ABC])(\d{1,2})", pin)
    if not m:
        return None
    port, n = m.group(1), int(m.group(2))
    if port == "A" and n <= 7:
        return n
    if port == "B" and n <= 1:
        return 8 + n
    if port == "C" and n <= 5:
        return 10 + n
    return None


def default_exe() -> str:
    return find("RENODE")


def find(var: str) -> str:
    """The program of an engine (simora/install.py); EngineError says how to get it."""
    from ..install import engine, missing
    if exe := engine(var):
        return exe
    raise EngineError(missing(var))
