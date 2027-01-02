# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""esp-emulator engine adapter (Espressif's esp-emu, a separate program the user installs): ESP32-C5 and C6 firmware, and
that of the ESP32, S3 and C3 on request (its Wi-Fi and BLE work, docs/network.md), with Simora's device models on its co-simulation socket (T-023).

The adapter is one consumer of the emulator's published protocol (proto/esp_cosim.proto in the esp-emulator
repository): it holds the chip's clock (TimeClaim: the chip runs only as far as it is granted and stops exactly
there), answers the I2C addresses and SPI chip selects of the board's parts, and reads and drives pins. Bus requests
go to the same model servers the other engines use (simora/bridge.py), over their line protocol, so strict timing,
traces and wired lines work alike. The CPU is halted (--gdb-halt) until the claims are accepted: no instruction runs
before the parts are there. Sensors that answer an edge within microseconds (DHT, DS18B20, HC-SR04) run inside the
emulator as its parts (esp-part/pins.c), armed over the control socket. A UART service and the
other nodes of a CAN bus hear and answer the firmware at stops 1 ms apart. The messages are encoded here by hand; no code of the emulator or its tools is used.
"""
import heapq
import json
import shutil
import signal
import re
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path

from ..runutil import board_pins, free_port
from ..pins import parse
from ..pinscan import esp as pin_uses
from .renode import EngineError, by_bus, find

GPIOS = {"esp32": [*range(20), 21, 22, 23, 25, 26, 27, *range(32, 40)], "esp32s3": [*range(22), *range(26, 49)],   # the pads each chip has
         "esp32c3": [*range(22)], "esp32c5": [*range(29)], "esp32c6": [*range(31)]}
ADC1 = {"esp32": (36, 37, 38, 39, 32, 33, 34, 35), "esp32s3": range(1, 11), "esp32c3": range(5), "esp32c5": range(1, 7), "esp32c6": range(7)}   # the pads of channels 0, 1, ..: data sheets, "Pin Overview"
PINS_WASM = Path(__file__).with_name("esp-part") / "pins.wasm"
CS_STANDS = 5_000       # ns a chip select stands low before the first transfer when the SPI controller drives it (ESP-IDF on the C6: 10 us)
CS_STANDS_AGAIN = 30_000   # the same where it may be a GPIO, which falls up to 13 us before (Verino's drivers on the C6)
CS_SLOTS = 3            # ESP-IDF (spi_bus_lock.c) gives devices with a chip select of the controller the slots 0, 1, .., those without 5, 4, ..
CS_LET_GO = 50_000_000  # ns high: the driver may have let the pin go and taken it again
NO_CS_LINE = 5          # cs_slot of a transfer for which the controller has no chip select enabled
LINE_STEP = 1_000_000   # ns at least between two stops while a step of a scenario runs: a line of the console has the time of the stop behind it
UART_STEP = 1_000_000   # ns between two stops while a UART service is on the board
NET_STEP = 5_000_000      # ns between two looks at the host's clock, with a network
WIFI = {"ssid": "simora", "password": "simora-pass"}   # the access point; board: {wifi: {ssid, password}}
LINES = {"i2c": ("sda", "scl"), "spi": ("sck", "mosi", "miso")}


def default_exe() -> str:
    return find("ESP_EMU")


# --- protobuf wire format: varints (type 0) and length-delimited fields (type 2) ---
def varint(n: int) -> bytes:
    out = bytearray()
    while n > 0x7F:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    return bytes(out) + bytes([n])


def num(field: int, value: int) -> bytes:
    return varint(field << 3) + varint(value)


def sub(field: int, body: bytes) -> bytes:
    return varint(field << 3 | 2) + varint(len(body)) + body


def _varint_at(b: bytes, i: int) -> tuple:
    v = shift = 0
    while True:
        v |= (b[i] & 0x7F) << shift
        shift += 7
        i += 1
        if not b[i - 1] & 0x80:
            return v, i


def fields(b: bytes) -> dict:
    """{field number: int or bytes}; of a repeated field the last."""
    out, i = {}, 0
    while i < len(b):
        key, i = _varint_at(b, i)
        kind = key & 7
        if kind == 0:
            out[key >> 3], i = _varint_at(b, i)
        elif kind == 2:
            n, i = _varint_at(b, i)
            out[key >> 3], i = b[i:i + n], i + n
        elif kind in (1, 5):
            n = 8 if kind == 1 else 4
            out[key >> 3], i = b[i:i + n], i + n
        else:
            raise EngineError(f"esp-emu: unknown field type {kind} in a message")
    return out


def packed(b: bytes) -> list:
    out, i = [], 0
    while i < len(b):
        v, i = _varint_at(b, i)
        out.append(v)
    return out


def edge_levels(first: int, widths: list, at_ns: int) -> list:
    """(level, ns) of a GpioEdges message: `first` at at_ns, the pin toggling after each width."""
    out, level = [(first, at_ns)], first
    for w in widths:
        at_ns, level = at_ns + w, 1 - level
        out.append((level, at_ns))
    return out


# --- claims ---
def spi_claim(select: int, bus: dict) -> bytes:
    return sub(3, b"".join(num(i, v) for i, v in enumerate([select, *(bus.get(k) for k in LINES["spi"])], 1) if v is not None))


def claims(board: dict, watch, spi: dict, also=()) -> list:
    """The Claim messages of a board: parts by the pads of their bus, all pins, the clock; also: pins that may select a missing part on a bus with parts."""
    pads_of = GPIOS[board["machine"]]
    buses = {b: {k: parse(v, "esp-emu") for k, v in lines.items()} for b, lines in (board.get("buses") or {}).items()}
    out, seen = [], set()
    for p in board.get("parts", []):
        if p["bus"].startswith("i2c") and (p["bus"], p["address"]) not in seen:   # parts behind a mux share one
            seen.add((p["bus"], p["address"]))
            b = buses[p["bus"]]
            out.append(sub(2, num(1, p["address"]) + num(2, b["scl"]) + num(3, b["sda"])))
    taken = {p["address"] for p in board.get("parts", []) if p["bus"].startswith("i2c")}
    for name, b in buses.items():   # the other addresses too, to hear which ones the firmware asks without an answer
        if name.startswith("i2c") and {"scl", "sda"} <= set(b):
            out += [sub(2, num(1, a) + num(2, b["scl"]) + num(3, b["sda"])) for a in range(0x08, 0x78) if a not in taken]
    selects = 0
    for bus, srv in spi.items():
        b = buses[bus]
        for cs in srv.by_cs:
            pads = [parse(cs, "esp-emu")] + [b.get(k) for k in LINES["spi"]]
            out.append(sub(3, b"".join(num(i, v) for i, v in enumerate(pads, 1) if v is not None)))
        out += [spi_claim(pin, b) for pin in also]
        for pin in list(srv.by_cs) + list(srv.by_dc):
            selects |= 1 << parse(pin, "esp-emu")
    used = {v for b in buses.values() for v in b.values()}
    for name, b in buses.items():   # a bus without a part: its transfers are handed over only for a chip select that is claimed, so each free pin is
        if name.startswith("spi") and name not in spi and "sck" in b:
            out += [spi_claim(pin, b) for pin in pads_of if pin not in used]
    every = sum(1 << p for p in pads_of)
    timed = sum(1 << p for p in {parse(w, "esp-emu") for w in watch}) & ~selects
    pwm = every & ~timed & ~selects if board.get("pwm_summary") else 0
    out.append(sub(1, num(1, every) + num(2, selects) + num(3, pwm) + num(4, timed)))
    out += [sub(5, num(1, pin)) for pin in pads_of if adc_channel(board["machine"], pin) is not None]
    if uart := buses.get("uart1"):   # named from the chip's end
        out.append(sub(4, num(1, uart["tx"]) + num(2, uart["rx"])))
    if can := buses.get("can0"):
        out.append(sub(25, num(1, can["tx"]) + num(2, can["rx"])))
    return out + [sub(23, b"")]


def pin_sensors(board: dict) -> dict:
    """{data or trigger pin: the pins of its part} for the single-wire and echo sensors of a board."""
    out = {}
    for p in board.get("parts", []):
        if p["bus"] == "pin":
            pins = p.get("pins") or {"D": p["pin"]}
            if set(pins) not in ({"D"}, {"trig", "echo"}):
                raise EngineError(f"{p['name']}: {p['model']} is not on esp-emu boards (its clock is faster than the "
                                  "emulator hands a pin change to a part, 2 to 7 us)")
            own = {"D": parse(pins.get("D") or pins["trig"], "esp-emu")}
            if "echo" in pins:
                own["E"] = parse(pins["echo"], "esp-emu")
            out[own["D"]] = own
    return out


def gpio_parts(board: dict) -> dict:
    """{first pin: the pins of its part} for the workbench's key matrices, analog multiplexers and TM1637 displays."""
    out = {}
    for g in board.get("gpio_parts", []):
        pins = {role: parse(pin, "esp-emu") for role, pin in (g.get("pins") or {}).items()}
        if g["type"] == "shift165":
            raise EngineError(f"{g['name']}: a 74HC165 is not on esp-emu boards (its clock is faster than the emulator "
                              "hands a pin change to a part, 2 to 7 us)")
        if g["type"] not in ("keypad", "amux16", "amux8", "tm1637"):
            continue
        kinds = {"tm1637": ("clk", "dio"), "keypad": ("r", "c")}.get(g["type"], ("s",))   # rows, then columns
        order = [pins[r] for k in kinds for r in sorted(pins) if r.startswith(k) and r != "sig"]
        out[order[0]] = {**{str(i): p for i, p in enumerate(order)}, **({"E": pins["sig"]} if "sig" in pins else {})}
    return out


class UartOut:
    """What a UART service sends (services/serial.py calls sendall, from any thread), kept until the chip stands still."""

    def __init__(self):
        self.lock, self.data = threading.Lock(), bytearray()

    def sendall(self, data: bytes):
        with self.lock:
            self.data += data

    def take(self) -> bytes:
        with self.lock:
            out, self.data = bytes(self.data), bytearray()
        return out

    def close(self):
        pass


class CanOut:
    """The way from services/can.py to the chip: its 16-byte frames, kept until the chip stands still (from any thread)."""

    def __init__(self):
        self.lock, self.frames = threading.Lock(), []

    def sendall(self, data: bytes):
        with self.lock:
            self.frames += [data[i:i + 16] for i in range(0, len(data), 16)]

    def take(self) -> list:
        with self.lock:
            out, self.frames = self.frames, []
        return out

    def close(self):
        pass


def can_frame(b: bytes) -> bytes:
    """A frame of services/can.py as the emulator's CanFrame message."""
    cid, dlc = struct.unpack_from("<IB", b)
    ext, rtr = cid >> 31 & 1, cid >> 30 & 1
    return (num(1, cid & (0x1FFFFFFF if ext else 0x7FF)) + num(2, ext) + num(3, rtr)
            + (num(8, dlc) if rtr else sub(7, b[8:8 + dlc])))


def can_bytes(frame: bytes) -> bytes:
    """A CanFrame message as services/can.py takes it."""
    f = fields(frame)
    data = f.get(7, b"")[:8]
    dlc = f.get(8, 0) if f.get(3) else len(data)
    return struct.pack("<IB3x", f.get(1, 0) | f.get(2, 0) << 31 | f.get(3, 0) << 30, dlc) + data.ljust(8, b"\0")


def adc_channel(machine: str, gpio) -> int | None:
    """ADC1 channel of a pin, None for a pin without one."""
    pads = ADC1.get(machine, range(0))
    return pads.index(gpio) if gpio in pads else None


class Link:
    """One line-protocol connection to a model server (bridge.py), as an engine's socket peripheral has."""

    def __init__(self, port: int):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=30)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.sock.makefile("rw", newline="\n")

    def tell(self, line: str, at_ns: int):
        self.f.write(f"{line} @{at_ns}\n")
        self.f.flush()

    def ask(self, line: str, at_ns: int) -> tuple:
        """The answer and the wired lines that changed with it: ("OK", [(gpio, level), ...])."""
        self.tell(line, at_ns)
        answer = self.f.readline()
        if not answer:
            raise EngineError("a device model closed its connection")
        body, _, lines = answer.strip().partition("L ") if " L " in answer or answer.startswith("L ") else (answer.strip(), "", "")
        v = lines.split()               # "<pin> <level>" or "<pin> <level>+<ns>", that much later
        return body.strip(), [(int(p), *(int(x) for x in level.partition("+")[::2] if x)) for p, level in zip(v[::2], v[1::2])]

    def close(self):
        self.f.close()
        self.sock.close()


class EspEmu:
    name = "esp-emu"
    lines_late = True         # a write on the bus does not wait for its answer: a line that it changes comes late by the round trip
    schedules_inputs = True   # drive(..., at=t) lands at exactly t in virtual time

    fine_s, _line_times = 0.0, ()   # fine_s: runner.py, _fine()

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=(), watch=(), spi=None, hostfwd=(), serials=None, can=None, udp=None, ble=None, kept=None):
        from .qemu import flash_image
        if set(serials or {}) - {1}:
            raise EngineError("esp-emu boards have services on UART1 only")
        image = kept or flash_image(firmware.parent, out, board["machine"])
        self._image = image
        settings = out / "esp-emu.json"
        settings.write_text(json.dumps({"autoupdate": False}))   # it replaces itself in the background otherwise
        port, gdb, control = _free_ports(3)
        self.uart_path, self._raw_path, self._raw_off = uart_path, out / "uart.raw", 0
        self.now, self.max_overshoot_s, self.analog_events = 0.0, 0.0, []
        self._base = self._chip = self._granted = 0   # ns: start of the chip's timeline, its clock on it, all grants
        self._waiting, self._reset_at = False, None   # events before a chip reset in this slice
        self._queue, self._n = [], 0                  # timed inputs not sent yet: (ns, n, gpio, level)
        self._events, self._pwm, self._open_reads = [], [], {}
        self._unowned, self._was, self._falls = {}, {}, {}   # SPI transfers without a part; each pin's last level and how often it fell from high
        self._runs = set()                # pins whose edges come in runs
        self._level, self._cs_fell = {}, {}           # chip selects: the only edge so far (ns), None once it rose
        self._cs_rose, self._cs_again = {}, {}        # its last rise, and a fall after a long high time (ns)
        self._by_gpio, self._asked_free = set(), set()   # selects of parts that the firmware drives as GPIOs; free pins that are claimed since (_ask_free)
        self._cs_stands, self._cs_owned = {}, set()   # whether it stood low before the first transfer since it fell; pins that once did in this start
        self.sock, self.links, self.spi, self._nobody, self._board = None, {}, {}, [], board
        self._control, self._seen, self._waves, self._violations, self._early = None, {}, [], [], {}
        self._sensors = pin_sensors(board)            # data or trigger pin -> its part's pins
        self._pin_parts = {**self._sensors, **gpio_parts(board)}
        self._spi_buses = {b for b in board.get("buses") or {} if b.startswith("spi")}
        self._taken = {parse(v, "esp-emu") for v in (*board_pins(board), *(v for b in (board.get("buses") or {}).values() for v in b.values()))}
        self._uart = (serials or {}).get(1)
        self._uart_in, self._uart_out = bytearray(), UartOut()
        self._can, self._can_out = can, CanOut()
        self.log, self._raw = open(out / "esp-emu.log", "w"), open(self._raw_path, "wb")
        self.uart_path.write_bytes(b"")
        self.version = (subprocess.run([exe, "--config", str(settings), "--version"], capture_output=True, text=True)
                        .stdout.strip().splitlines() or ["esp-emu"])[-1].strip()
        command = [exe, "--config", str(settings), "--chip", board["machine"], "--firmware", str(image), "--save-state",
                   "--console", "usb-jtag" if board.get("uart") == "usb" else "uart0", "--gdb", str(gdb), "--gdb-halt", "--cosim-tcp", f"127.0.0.1:{port}"] + self._part_args(out, control)
        pipes = dict(stdin=subprocess.PIPE, stdout=self._raw, stderr=self.log, cwd=out)
        if ble:   # its controller is services/ble.py; the firmware's calls to the chip's are found by their names
            command += ["--elf", str(firmware), "--no-panic-intercept", "--ble-hci", f"tcp:127.0.0.1:{ble.port}"]
        self._net, self._wall, self._paced = None, time.monotonic(), bool(ble) or board.get("network") == "user"
        if board.get("network") == "user":
            from ..services import GUEST_IP
            from .netns import NetNs
            wifi = {**WIFI, **board.get("wifi", {})}
            command += ["--wifi-ssid", wifi["ssid"], "--wifi-password", wifi["password"],
                        "--net", "user,net=10.0.2.0/24" + "".join(f",hostfwd=tcp:127.0.0.1:{h}-:{g}" for h, g in hostfwd)]
            (out / "resolv.conf").write_text(f"nameserver {GUEST_IP}\n")
            try:
                self._net = NetNs(command, GUEST_IP, {**dict(forwards), **({f"127.0.0.1:{ble.port}": ble.port} if ble else {})},
                                  {at[1]: fn for at, fn in (udp.handlers if udp else {}).items()}, [h for h, _ in hostfwd],
                                  str(out / "resolv.conf"), **pipes)
            except OSError as ex:
                self.log.close()
                self._raw.close()
                raise EngineError(str(ex)) from ex
            self.proc = self._net.proc
        else:
            self.proc = subprocess.Popen(command + ["--net", "user"], **pipes)
        try:
            for p in board.get("parts", []):
                if p["bus"].startswith("i2c") and p["address"] not in self.links:
                    self.links[p["address"]] = Link(parts[p["name"]].port)
            self.spi = {int(bus[3:]): (Link(srv.port), [parse(c, "esp-emu") for c in srv.by_cs],
                                       [parse(c, "esp-emu") for c in srv.by_dc]) for bus, srv in (spi or {}).items()}
            for _, selects, _ in self.spi.values():   # a pin the chip does not drive reads high here (pull-up), so
                for pin in selects:                   # the firmware's first "deselect" is no change and no message
                    self._select(pin, 1, 0)
            self.sock = self._connect(port)
            self._register = lambda also=(): self._send(sub(4, num(1, 1) + sub(2, b"simora") + b"".join(sub(3, c) for c in claims(board, watch, spi or {}, also))))
            self._register()
            self._gdb = gdb
            with self._connect(gdb) as g:   # the CPU stands at its reset vector: let it go and leave the debugger
                g.sendall(b"+$D#44")
                g.settimeout(10)
                g.recv(64)
            ack = fields(self._recv()[1].get(5, b""))
            if not ack.get(5):
                raise EngineError("esp-emu refused the board: " + ack.get(6, b"no reason given").decode(errors="replace"))
            while not self._waiting:        # it stands where the registration reached it: a few instructions of ROM
                self._message(*self._recv())
            self._granted = self._chip
            if self._pin_parts:
                self._control = self._connect(control)
                self._control_f = self._control.makefile("rw", newline="\n")
            if self._uart:
                with self._uart.lock:
                    self._uart.sock = self._uart_out
        except (OSError, EngineError) as ex:
            self.close()
            raise ex if isinstance(ex, EngineError) else EngineError(f"esp-emu did not start: {ex}; see esp-emu.log") from ex

    def registers(self, at: int, words: int) -> list:
        """Peripheral registers through the emulator's debugger port (simora/pinscan.py). Halting the CPU costs the run a little: for a run whose times nobody reads."""
        return self.registers_of([(at, words)])[0]

    def registers_of(self, spans: list) -> list:
        """registers() of several places. Asked in one go: the emulator looks at its debugger port every 10 ms only."""
        asked = [(at + 4 * n, min(64, words - n)) for at, words in spans for n in range(0, words, 64)]
        with self._connect(self._gdb) as g:
            g.settimeout(10)
            g.sendall(b"+".join(f"${t}#{sum(t.encode()) & 0xFF:02x}".encode() for t in ("?", *(f"m{at:x},{4 * n:x}" for at, n in asked), "D")))
            answer = b""
            while len(told := re.findall(rb"\$([^#]*)#..", answer)) < len(asked) + 2:
                if not (piece := g.recv(4096)):
                    raise EngineError("esp-emu closed its debugger port")
                answer += piece
        for (at, n), t in zip(asked, told[1:], strict=False):
            if len(t) != 8 * n:
                raise EngineError(f"esp-emu: no registers at {at:#x}: {t[:40].decode(errors='replace')}")
        got = iter(struct.unpack(f"<{sum(n for _, n in asked)}I", bytes.fromhex(b"".join(told[1:-1]).decode())))
        return [[next(got) for _ in range(words)] for _, words in spans]

    # --- the socket ---
    def _connect(self, port: int) -> socket.socket:
        end = time.monotonic() + 30
        while True:
            try:
                s = self._net.connect(port, 60) if self._net else socket.create_connection(("127.0.0.1", port), timeout=60)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                return s
            except ConnectionRefusedError:
                if self.proc.poll() is not None or time.monotonic() > end:
                    raise EngineError("esp-emu ended or did not open its socket; see esp-emu.log") from None
                time.sleep(0.02)

    def _send(self, body: bytes):
        self.sock.sendall(struct.pack("<I", len(body)) + body)

    def _read_whole(self, n: int) -> bytes:
        """n bytes, or fewer when the emulator has closed. Not MSG_WAITALL: on a Python socket with a timeout it returns what is there."""
        got = b""
        while len(got) < n and (piece := self.sock.recv(n - len(got))):
            got += piece
        return got

    def _recv(self) -> tuple:
        head = self._read_whole(4)
        if len(head) == 4:
            n = struct.unpack("<I", head)[0]
            frame = self._read_whole(n)
            if len(frame) == n and n >= 2:
                t = struct.unpack("<H", frame[:2])[0]
                return frame[2:2 + t].decode(), fields(frame[2 + t:])
        raise EngineError(f"esp-emu closed its socket (exit code {self.proc.poll()}); see esp-emu.log")

    # --- time ---
    @property
    def clock(self) -> float:
        return (self._base + self._chip) / 1e9

    def run_for(self, seconds: float):
        target = round((self.now + seconds) * 1e9)
        while self._queue and self._queue[0][0] <= target:
            at, _, pin, level = heapq.heappop(self._queue)
            self._drive_at(pin, level, max(at - self._base, self._chip))
        self._serve_can()
        while target > self._granted:
            to = min(target, self._granted + UART_STEP) if self._uart or self._can else target
            if self.fine_s:
                to = min(to, self._granted + max(LINE_STEP, round(self.fine_s * 1e9)))
            if self._paced:   # the network and the BLE model answer in the host's time: the chip does not run ahead of it
                to = min(to, self._granted + NET_STEP)
                ahead = self._wall + self._granted / 1e9 - time.monotonic()
                if ahead > 0:
                    time.sleep(ahead)
                else:
                    self._wall -= ahead
            self._waiting = False
            self._send(sub(40, num(1, to - self._granted)))
            self._granted = to
            try:
                while not self._waiting:
                    self._message(*self._recv())
            except socket.timeout:
                raise EngineError("esp-emu did not stop at the end of the slice") from None
            if self._uart:
                self._serve_uart()
            self._serve_can()
            if self.fine_s:
                self._copy_uart()
        self._ask_free()
        self._end_reads()
        self.max_overshoot_s = max(self.max_overshoot_s, self.clock - target / 1e9)
        self.now = target / 1e9
        self._copy_uart()
        self._read_sensors()

    def _message(self, topic: str, m: dict):
        if topic == "SIM/RESET":   # the chip starts a new timeline; the board's time goes on
            self._base += self._chip   # up to 1 ms short: the last message before it; set right at the next stop
            self._chip, self._reset_at = 0, len(self._events)
            self._cs_owned.clear()
        at = m.get(1, self._chip)
        if 15 in m:       # GpioEdges: stamped with its first edge, which may lie before the last message
            e = fields(m[15])
            pin = e.get(1, 0)
            self._runs.add(pin)
            run = [(self._base + t, pin, lv) for lv, t in edge_levels(e.get(2, 0), packed(e.get(3, b"")), at)]
            # a GpioLevel sent just before the run, stamped inside it, can carry the level from before its last edge (seen on the
            # ESP32-C5: low 20 ns after a rise): the run tells every edge of its time, so it wins
            self._events = [x for x in self._events if x[1] != pin or not run[0][0] <= x[0] <= run[-1][0]] + run
            return
        self._chip = max(self._chip, at)
        if 3 in m:        # GpioLevel
            g = fields(m[3])
            if g.get(1, 0) in self._runs and at == self._granted - self._base:
                return   # the level where a grant ends, inside a waveform: its last edges come with the next run, and tell it themselves
            self._events.append((self._base + at, g.get(1, 0), g.get(2, 0)))
            pin, level = g.get(1, 0), g.get(2, 0)
            self._select(pin, level, self._base + at)
            if not level and self._was.get(pin):
                self._falls[pin] = self._falls.get(pin, 0) + 1
            self._was[pin] = level
            return
        if 7 in m:
            self._bus(fields(m[7]))
        elif 10 in m:     # UartTx: the service hears it at the next stop
            self._uart_in += fields(m[10]).get(2, b"")
        elif 46 in m and self._can:   # TwaiBus: the controller joins the bus or leaves it
            with self._can.lock:
                self._can.sock = self._can_out if fields(m[46]).get(3) else None
        elif 47 in m and self._can:   # TwaiTx: a frame the chip has put on the bus; an answer goes out at the next stop
            self._can.on_frame(can_bytes(fields(m[47]).get(1, b"")))
        elif 12 in m:     # PwmState: a waveform, or period 0 when there is none
            p = fields(m[12])
            if p.get(2):
                self._pwm.append((p.get(1, 0), 100.0 * p.get(3, 0) / p[2], 1e9 / p[2], self._base + at))
        elif 41 in m:     # TimeWaiting: grants carry across a reset, so the board's time is what was granted
            if self._reset_at is not None:
                late = self._granted - self._base - self._chip
                self._base += late
                self._events[self._reset_at:] = [(t + late, *e) for t, *e in self._events[self._reset_at:]]
                self._reset_at = None
            self._waiting = True

    # --- buses ---
    def _bus(self, req: dict):
        ns = self._base + self._chip
        if 2 in req:
            t = fields(req[2])
            ack, data, op = *self._i2c(t, ns), 1
        elif 3 in req:
            t = fields(req[3])
            data, ack, op = self._spi(t, ns), True, 2
            if not t.get(4):   # a write: nobody waits for an answer
                return
        else:
            raise EngineError("esp-emu asked for a bus Simora does not serve")
        self._send(sub(8, num(1, req.get(1, 0)) + num(2, int(ack)) + sub(3, data) + num(4, op)))

    def i2c_nobody(self) -> dict:
        """The I2C addresses that the firmware asked and no part of the board has. The message does not say the bus: with two, "i2c"."""
        buses = [b for b in self._board.get("buses") or {} if b.startswith("i2c")]
        return by_bus((buses[0] if len(buses) == 1 else "i2c", hex(a)) for a in self._nobody)

    def _i2c(self, t: dict, ns: int) -> tuple:
        addr, write, n = t.get(2, 0), t.get(3, b""), t.get(4, 0)
        link = self.links.get(addr)
        if link is None:   # claims() asks for every address of a bus: nobody is there, which is worth telling
            if (addr & 0x7F) not in self._nobody:
                self._nobody.append(addr & 0x7F)
            return False, b""
        if t.get(5):                    # the next piece of the read before it
            return True, self._read(link, n, ns)
        self._end_reads()
        if write or not n:
            taken = self._ask(link, "S", ns)
            if taken == "NACK":
                self._ask(link, "F", ns)
                return False, b""
            if write:
                self._ask(link, "W " + write.hex(" ").upper(), ns)
                if taken == "OK N " + write.hex().upper():      # the part does not acknowledge the last byte
                    self._ask(link, "F", ns)
                    return False, b""
        if n:
            if self._ask(link, "A", ns) == "NACK":
                self._ask(link, "F", ns)
                return False, b""
            self._open_reads[addr] = link   # its stop follows the last piece, which nothing announces
            return True, self._read(link, n, ns)
        self._ask(link, "F", ns)
        return True, b""

    def _read(self, link: Link, n: int, ns: int) -> bytes:
        return bytes.fromhex(self._ask(link, f"R {n}", ns))

    def _end_reads(self):
        for link in self._open_reads.values():
            self._ask(link, "F", self._base + self._chip)
        self._open_reads = {}

    def _ask(self, link: Link, line: str, ns: int) -> str:
        answer, lines = link.ask(line, ns)
        for pin, level, *later in lines:   # a wired line (interrupt, data ready) changes on the same bus cycle, or at its time
            self._drive_at(pin, level, ns - self._base + sum(later))
        return answer

    def _select(self, pin: int, level: int, ns: int):
        """A chip select or data/command pin of an SPI bus changed: the bus server hears it, in order."""
        if self._level.get(pin) == level:
            return
        if self._cs_stands.pop(pin, None) is False and level and pin not in self._cs_owned:
            self._by_gpio.add(pin)
        if level and self._chip < 1_000_000:   # power-up or a chip reset let the pin go: nothing known about it
            self._cs_fell.pop(pin, None)
        elif level:                     # the firmware drives this chip select itself: the controller never shows an edge
            self._cs_fell[pin], self._cs_rose[pin] = None, ns
        elif pin not in self._cs_fell:
            self._cs_fell[pin] = ns
        elif pin in self._cs_owned or ns - self._cs_rose.get(pin, ns) >= CS_LET_GO:   # or its driver was removed and installed again
            self._cs_again[pin] = ns
        for link, selects, dcs in self.spi.values():
            if pin in selects or pin in dcs:
                self._level[pin] = level
                link.tell(f"C GPIO{pin} {level}", ns)

    def _spi(self, t: dict, ns: int) -> bytes:
        if t.get(1, 0) not in self.spi:
            return self._spi_unowned(t)
        link, selects, dcs = self.spi[t.get(1, 0)]
        levels = t.get(5, 0)            # every pin as this transfer was clocked
        for pin in selects + dcs:
            self._select(pin, levels >> pin & 1, ns)
        # The controller drives chip select itself when no pin is low, or (its pin then stands low from the moment the
        # driver took it) when the only edge so far came long before this transfer; a GPIO falls just before it.
        low = [pin for pin in selects if not levels >> pin & 1]
        slot = t.get(2, 0)
        if self._asked_free and not low and self._by_gpio.issuperset(selects):   # every part's select is a GPIO and high: this is for somebody else
            return self._spi_unowned(t)
        first = slot < CS_SLOTS and len(selects) <= CS_SLOTS   # a slot of a device whose chip select the controller drives
        for pin in low:
            if (fell := self._cs_again.pop(pin, None)) is not None and slot != NO_CS_LINE and (
                    ns - fell >= (CS_STANDS if first and pin in self._cs_owned else CS_STANDS_AGAIN)):
                self._cs_fell[pin] = fell
            if self._cs_fell.get(pin) is None:
                continue
            # judged once: a GPIO held low over several transfers is not the controller's; again only where the slot tells nothing
            if pin not in self._cs_stands or (slot < CS_SLOTS < len(selects) and not self._cs_stands[pin]):
                self._cs_stands[pin] = ns - self._cs_fell[pin] >= (CS_STANDS if first else CS_STANDS_AGAIN)
            if self._cs_stands[pin] and slot != NO_CS_LINE:
                self._cs_owned.add(pin)
        stands = [] if t.get(2, 0) == NO_CS_LINE else [pin for pin in low if self._cs_fell.get(pin) is not None and self._cs_stands.get(pin)]
        own = stands or ([] if low else selects)
        if len(own) > 1:
            raise EngineError("esp-emu: the firmware lets the SPI controller drive chip select; with several parts on "
                              "one bus Simora cannot tell which one is meant (drive chip select as a GPIO)")
        if own:
            link.tell(f"C GPIO{own[0]} 1", ns)
            link.tell(f"C GPIO{own[0]} 0", ns)
        head = b"".join(fields(t[k]).get(3, b"") for k in (6, 7) if k in t) + bytes(t.get(8, 0) // 8)
        tx, n = t.get(3, b""), t.get(4, 0)
        out = head + tx + bytes(max(0, n - len(tx)))
        got = bytes.fromhex(self._ask(link, "X " + out.hex(" "), ns)) if out else b""
        if own and not t.get(12):       # not SPI_TRANS_CS_KEEP_ACTIVE
            link.tell(f"C GPIO{own[0]} 1", ns)
        return got[len(head):len(head) + n]

    def _ask_free(self):
        """On a bus with parts the emulator tells nothing of transfers for other chip selects. Pins that fell and are nobody's are claimed too, but only
        once the firmware has driven the select of every part as a GPIO: without a known select low a transfer is else taken for one of the unit's own."""
        if not self.spi or not all(self._by_gpio.issuperset(selects) for _, selects, _ in self.spi.values()):
            return
        if free := {p for p, n in self._falls.items() if n > 1} - self._taken - self._asked_free:
            self._asked_free |= free
            self._register(sorted(self._asked_free))

    def _spi_unowned(self, t: dict) -> bytes:
        """A transfer on a bus without a part: counted with the pins that are low, for spi_nobody()."""
        sent, n = len(t.get(3, b"")), t.get(4, 0)
        total, pins = self._unowned.setdefault(f"spi{t.get(1, 0)}", [0, {}])
        size = max(sent, n)
        self._unowned[f"spi{t.get(1, 0)}"][0] = total + size
        for pin, falls in self._falls.items():
            if not t.get(5, 0) >> pin & 1:
                was = pins.get(pin, (0, 0, 0))
                pins[pin] = was[0] + size, was[1] + (was[2] != falls), falls
        return b"\xff" * n

    def spi_nobody(self) -> dict:
        """{bus: (bytes that no part of the board got, {pin: (bytes while it was low, times it fell for them)})}. A chip select that the unit drives itself
        (ESP-IDF) does not fall: the pin matrix names it, with all bytes of a bus without a part and with 0 of one with parts, where they are not told."""
        out = {bus: (n, {f"GPIO{p}": v[:2] for p, v in pins.items()}) for bus, (n, pins) in self._unowned.items()}
        try:
            uses = pin_uses(self, self._board["machine"], {}) if self._spi_buses else {}
        except (EngineError, OSError):   # it has ended, or does not answer now
            return out
        for pin, use in uses.items():
            unit, _, line = use.lower().partition(" ")
            if unit in self._spi_buses and line == "cs" and int(pin[4:]) not in self._taken:
                n, pins = out.setdefault(unit, (0, {}))
                pins.setdefault(pin, (n, 1 if n else 0))
        return out

    def type(self, data: bytes):
        """To the console UART, as from a serial monitor."""
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def _serve_uart(self):
        """The chip stands still: the service takes what it sent, and what the service has said goes in."""
        if self._uart_in:
            data, self._uart_in = bytes(self._uart_in), bytearray()
            with self._uart.lock:
                self._uart.wire.append((">", data.hex()))
                self._uart.on_bytes(data)
        data = self._uart_out.take()
        for i in range(0, len(data), 4096):
            self._send(num(1, self._chip) + sub(11, sub(1, data[i:i + 4096])))

    def _serve_can(self):
        """The chip stands still: what the other nodes send goes onto the bus, in order."""
        for b in self._can_out.take():
            self._send(num(1, self._chip) + sub(48, sub(1, can_frame(b))))

    # --- pin sensors: parts inside the emulator (esp-part/pins.c) ---
    def _part_args(self, out: Path, control: int) -> list:
        if not self._pin_parts:
            return []
        shutil.copy(PINS_WASM, out / "pins.wasm")
        (out / "esp-parts.json").write_text(json.dumps({"parts": {
            f"p{pin}": {"module": "pins.wasm", "pins": pins} for pin, pins in self._pin_parts.items()}}))
        return ["--cosim-board", str(out / "esp-parts.json"), "--control-tcp", f"127.0.0.1:{control}"]

    def _tell_part(self, pin: int, command: str) -> str:
        if pin not in self._pin_parts:
            raise EngineError(f"no pin part on GPIO{pin}")
        self._control_f.write(f"part p{pin} {command}\n")
        self._control_f.flush()
        answer = self._control_f.readline().strip()
        if not answer.startswith("ok"):
            raise EngineError(f"esp-emu: part on GPIO{pin}: {answer or 'the control socket closed'}")
        return answer[2:].strip()

    def arm_wave(self, name: str, f: dict):
        times = ",".join(str(int(f[k])) for k in ("min_low_ns", "wait_ns", "resp_low_ns", "resp_high_ns", "bit_low_ns",
                                                  "high0_ns", "high1_ns", "end_low_ns"))
        word = f["bits"] << (-f["nbits"] % 8)         # the first bit is the highest of the first byte
        self._tell_part(parse(name, "esp-emu"), f"input W,{times},{f['nbits']},{word:0{(f['nbits'] + 7) // 8 * 2}x}")

    def arm_echo(self, trig: str, echo: str, e: dict):
        self._tell_part(parse(trig, "esp-emu"),
                        f"input E,{int(e['min_high_ns'])},{int(e['delay_ns'])},{int(e['width_ns'])}")

    def arm_onewire(self, name: str, o: dict):
        self._tell_part(parse(name, "esp-emu"), f"input O,{o['rom'].hex()},{int(o['temp16'])},{o['th']},{o['tl']},"
                                                f"{o['cfg']},{1 if o['strict'] else 0}")

    def arm_keypad(self, slot: int, rows: list, cols: list, pressed: int):
        self._tell_part(parse(rows[0], "esp-emu"), f"input K,{len(rows)},{len(cols)},{int(pressed)}")

    def arm_amux(self, slot: int, sel: list, sig: str, volts: list):
        self._tell_part(parse(sel[0], "esp-emu"), f"input A,{len(sel)}," + ",".join(str(round(v * 1000)) for v in volts))

    def arm_tm1637(self, clk: str, dio: str):
        self._tell_part(parse(clk, "esp-emu"), "input T")

    def _read_sensors(self):
        """Frames sent and slots out of spec since the last slice, from what each part shows."""
        for pin in self._sensors:
            show = dict(x.split("=", 1) for x in self._tell_part(pin, "state").replace(",", " ").split() if "=" in x)
            w, v = int(show.get("w", 0)), int(show.get("v", 0))
            w0, v0 = self._seen.get(pin, (0, 0))
            self._seen[pin] = (w, v)
            if w > w0:
                self._waves.append((f"GPIO{pin}", (self._base + int(show["t"])) / 1e9))
            self._violations += [(f"GPIO{pin}", self.now)] * (v - v0)
            if int(show.get("e", 0)):
                self._early[f"GPIO{pin}"] = f"a finished conversion {int(show['e']) - 1} of {show['n']} ms"

    def setup_faults(self) -> list:
        return list(self._early.items())

    def read_waves(self) -> list:
        out, self._waves = self._waves, []
        return out

    def read_violations(self) -> list:
        out, self._violations = self._violations, []
        return out

    # --- pins ---
    EDGE_LAG_S = 0.002   # a run of fast edges is reported when it is full: the last ones of a slice come with the next

    def line_id(self, name: str) -> str:
        return str(parse(name, "esp-emu"))

    def _drive_at(self, pin: int, level: int, chip_ns: int):
        self._send(num(1, chip_ns) + sub(6, num(1, pin) + num(2, 1 if level else 0)))

    def drive(self, name: str, level: int, at: float | None = None):
        pin = parse(name, "esp-emu")
        if any(pins.get("E") == pin for pins in self._sensors.values()):
            return                          # an echo output is its part's: levels on a pin AND
        if at is None:
            self._drive_at(pin, level, self._chip)
        else:                           # kept here until its slice: a chip reset empties the emulator's own queue
            self._n += 1
            heapq.heappush(self._queue, (round(at * 1e9), self._n, pin, level))

    def drive_burst(self, name: str, steps: list):
        for dt, level in steps:
            self.drive(name, level, at=self.clock + 0.002 + dt)

    def analog(self, name: str, volts: float):
        self._send(num(1, self._chip) + sub(13, num(1, parse(name, "esp-emu")) + num(2, max(0, round(volts * 1000)))))
        self.analog_events.append((name, float(volts), round(self.now, 9)))

    def read_gpio(self) -> list:
        out, self._events = sorted(self._events, key=lambda e: e[0]), []   # edges come in runs, pin by pin
        return [(f"GPIO{pin}", level, t / 1e9) for t, pin, level in out]

    def read_pwm(self) -> list:
        out, self._pwm = self._pwm, []
        return [(f"GPIO{pin}", duty, hz, t / 1e9) for pin, duty, hz, t in out]

    # --- console ---
    def _copy_uart(self):
        with open(self._raw_path, "rb") as f:
            f.seek(self._raw_off)
            data = f.read()
        self._raw_off += len(data)
        if data:
            with open(self.uart_path, "ab") as f:
                f.write(data)
            self._line_times += (self.clock,) * data.count(b"\n")

    def line_times(self) -> list:
        """The end of the shortest slice in which each line came; the emulator says nothing of the console's time."""
        out, self._line_times = self._line_times, ()
        return list(out)

    def hold_bus(self, bus: str, line: int, pulses: int = 9):
        raise EngineError("fault stuck and stretching: not on the C5 and C6 (docs/limits.md)")

    def cut_power(self, path: Path) -> Path:
        """The process asked to end, which writes the flash into its image (--save-state): a new engine takes that as `kept`."""
        before = self._image.read_bytes()
        self.proc.send_signal(signal.SIGINT)
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        self.close()
        if len(self._image.read_bytes()) != len(before):
            raise EngineError("esp-emu did not leave a whole flash image; see esp-emu.log")
        return self._image

    def close(self):
        for link in list(self.links.values()) + [s[0] for s in self.spi.values()]:
            link.close()
        if self._uart and self._uart.sock is self._uart_out:
            self._uart.sock = None
        for s in (self.sock, self._control):
            if s:
                s.close()
        self.proc.kill()
        self.proc.wait(timeout=10)
        if self._net:
            self._net.close()
        self.log.close()
        self._raw.close()


def _free_ports(n: int) -> list:
    ports = set()
    while len(ports) < n:
        ports.add(free_port())
    return list(ports)
