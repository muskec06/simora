# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""esp-emulator engine adapter (Espressif's esp-emu, a separate program the user installs): ESP32-C6 firmware with
Simora's device models on its co-simulation socket (T-023).

The adapter is one consumer of the emulator's published protocol (proto/esp_cosim.proto in the esp-emulator
repository): it holds the chip's clock (TimeClaim: the chip runs only as far as it is granted and stops exactly
there), answers the I2C addresses and SPI chip selects of the board's parts, and reads and drives pins. Bus requests
go to the same model servers the other engines use (simora/bridge.py), over their line protocol, so strict timing,
traces and wired lines work alike. The CPU is halted (--gdb-halt) until the claims are accepted: no instruction runs
before the parts are there. The messages are encoded here by hand; no code of the emulator or its tools is used.
"""
import heapq
import json
import os
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

from ..pins import parse
from .renode import EngineError

GPIOS = {"esp32c6": 31}   # GPIO0..GPIO30
LINES = {"i2c": ("sda", "scl"), "spi": ("sck", "mosi", "miso")}


def default_exe() -> str:
    exe = os.environ.get("ESP_EMU") or shutil.which("esp-emu")
    if not exe:
        raise EngineError("esp-emu not found: install Espressif's esp-emulator and set ESP_EMU to the program "
                          "(github.com/espressif/esp-emulator, releases)")
    return exe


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
def claims(board: dict, watch, spi: dict) -> list:
    """The Claim messages of a board: parts by the pads of their bus, all pins, the clock."""
    n = GPIOS[board["machine"]]
    buses = {b: {k: parse(v, "esp-emu") for k, v in lines.items()} for b, lines in (board.get("buses") or {}).items()}
    out, seen = [], set()
    for p in board.get("parts", []):
        if p["bus"].startswith("i2c") and (p["bus"], p["address"]) not in seen:   # parts behind a mux share one
            seen.add((p["bus"], p["address"]))
            b = buses[p["bus"]]
            out.append(sub(2, num(1, p["address"]) + num(2, b["scl"]) + num(3, b["sda"])))
    selects = 0
    for bus, srv in spi.items():
        b = buses[bus]
        for cs in srv.by_cs:
            pads = [parse(cs, "esp-emu")] + [b.get(k) for k in LINES["spi"]]
            out.append(sub(3, b"".join(num(i, v) for i, v in enumerate(pads, 1) if v is not None)))
        for pin in list(srv.by_cs) + list(srv.by_dc):
            selects |= 1 << parse(pin, "esp-emu")
    every = (1 << n) - 1
    timed = sum(1 << p for p in {parse(w, "esp-emu") for w in watch}) & ~selects
    pwm = every & ~timed & ~selects if board.get("pwm_summary") else 0
    out.append(sub(1, num(1, every) + num(2, selects) + num(3, pwm) + num(4, timed)))
    out += [sub(5, num(1, pin)) for pin in range(n) if adc_channel(board["machine"], pin) is not None]
    return out + [sub(23, b"")]


def adc_channel(machine: str, gpio) -> int | None:
    """ADC1 channel of a pin: the C6 has GPIO0..GPIO6 on channels 0..6 (ESP32-C6 datasheet, table 2-7)."""
    return gpio if machine == "esp32c6" and gpio is not None and 0 <= gpio <= 6 else None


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
        v = [int(x) for x in lines.split()]
        return body.strip(), list(zip(v[::2], v[1::2]))

    def close(self):
        self.f.close()
        self.sock.close()


class EspEmu:
    name = "esp-emu"
    schedules_inputs = True   # drive(..., at=t) lands at exactly t in virtual time

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=(), watch=(), spi=None, hostfwd=(), serials=None, can=None):
        from .qemu import flash_image
        if serials or can:
            raise EngineError("esp-emu boards have no serial or CAN services yet (docs/steps/phase-6)")
        image = flash_image(firmware.parent, out, board["machine"])
        settings = out / "esp-emu.json"
        settings.write_text(json.dumps({"autoupdate": False}))   # it replaces itself in the background otherwise
        port, gdb = _free_ports(2)
        self.uart_path, self._raw_path, self._raw_off = uart_path, out / "uart.raw", 0
        self.now, self.max_overshoot_s, self.analog_events = 0.0, 0.0, []
        self._base = self._chip = self._granted = 0   # ns: start of the chip's timeline, its clock on it, all grants
        self._waiting, self._reset_at = False, None   # events before a chip reset in this slice
        self._queue, self._n = [], 0                  # timed inputs not sent yet: (ns, n, gpio, level)
        self._events, self._pwm, self._open_reads = [], [], {}
        self._level = {}
        self.sock, self.links, self.spi = None, {}, {}
        self.log, self._raw = open(out / "esp-emu.log", "w"), open(self._raw_path, "wb")
        self.uart_path.write_bytes(b"")
        self.version = (subprocess.run([exe, "--config", str(settings), "--version"], capture_output=True, text=True)
                        .stdout.strip().splitlines() or ["esp-emu"])[-1].strip()
        self.proc = subprocess.Popen([exe, "--config", str(settings), "--chip", board["machine"], "--firmware", str(image),
                                      "--net", "user", "--console", "uart0", "--gdb", str(gdb), "--gdb-halt",
                                      "--cosim-tcp", f"127.0.0.1:{port}"], stdin=subprocess.DEVNULL,
                                     stdout=self._raw, stderr=self.log, cwd=out)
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
            self._send(sub(4, num(1, 1) + sub(2, b"simora")
                           + b"".join(sub(3, c) for c in claims(board, watch, spi or {}))))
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
        except (OSError, EngineError) as ex:
            self.close()
            raise ex if isinstance(ex, EngineError) else EngineError(f"esp-emu did not start: {ex}; see esp-emu.log") from ex

    # --- the socket ---
    def _connect(self, port: int) -> socket.socket:
        end = time.monotonic() + 30
        while True:
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=60)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                return s
            except ConnectionRefusedError:
                if self.proc.poll() is not None or time.monotonic() > end:
                    raise EngineError("esp-emu ended or did not open its socket; see esp-emu.log") from None
                time.sleep(0.02)

    def _send(self, body: bytes):
        self.sock.sendall(struct.pack("<I", len(body)) + body)

    def _recv(self) -> tuple:
        head = self.sock.recv(4, socket.MSG_WAITALL)
        if len(head) == 4:
            n = struct.unpack("<I", head)[0]
            frame = self.sock.recv(n, socket.MSG_WAITALL)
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
        if target > self._granted:
            self._waiting = False
            self._send(sub(40, num(1, target - self._granted)))
            self._granted = target
            try:
                while not self._waiting:
                    self._message(*self._recv())
            except socket.timeout:
                raise EngineError("esp-emu did not stop at the end of the slice") from None
        self._end_reads()
        self.max_overshoot_s = max(self.max_overshoot_s, self.clock - target / 1e9)
        self.now = target / 1e9
        self._copy_uart()

    def _message(self, topic: str, m: dict):
        if topic == "SIM/RESET":   # the chip starts a new timeline; the board's time goes on
            self._base += self._chip   # up to 1 ms short: the last message before it; set right at the next stop
            self._chip, self._reset_at = 0, len(self._events)
        at = m.get(1, self._chip)
        if 15 in m:       # GpioEdges: stamped with its first edge, which may lie before the last message
            e = fields(m[15])
            self._events += [(self._base + t, e.get(1, 0), lv) for lv, t in
                             edge_levels(e.get(2, 0), packed(e.get(3, b"")), at)]
            return
        self._chip = max(self._chip, at)
        if 3 in m:        # GpioLevel
            g = fields(m[3])
            self._events.append((self._base + at, g.get(1, 0), g.get(2, 0)))
            self._select(g.get(1, 0), g.get(2, 0), self._base + at)
            return
        if 7 in m:
            self._bus(fields(m[7]))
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

    def _i2c(self, t: dict, ns: int) -> tuple:
        addr, write, n = t.get(2, 0), t.get(3, b""), t.get(4, 0)
        link = self.links.get(addr)
        if link is None:
            return False, b""
        if t.get(5):                    # the next piece of the read before it
            return True, self._read(link, n, ns)
        self._end_reads()
        if write or not n:
            if self._ask(link, "S", ns) == "NACK":
                self._ask(link, "F", ns)
                return False, b""
            if write:
                self._ask(link, "W " + write.hex(" ").upper(), ns)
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
        for pin, level in lines:        # a wired line (interrupt, data ready) changes on the same bus cycle
            self._drive_at(pin, level, ns - self._base)
        return answer

    def _select(self, pin: int, level: int, ns: int):
        """A chip select or data/command pin of an SPI bus changed: the bus server hears it, in order."""
        if self._level.get(pin) == level:
            return
        for link, selects, dcs in self.spi.values():
            if pin in selects or pin in dcs:
                self._level[pin] = level
                link.tell(f"C GPIO{pin} {level}", ns)

    def _spi(self, t: dict, ns: int) -> bytes:
        if t.get(1, 0) not in self.spi:
            return b""
        link, selects, dcs = self.spi[t.get(1, 0)]
        levels = t.get(5, 0)            # every pin as this transfer was clocked
        for pin in selects + dcs:
            self._select(pin, levels >> pin & 1, ns)
        own = all(levels >> pin & 1 for pin in selects)   # no pin is low: the controller drives chip select itself
        if own and len(selects) > 1:
            raise EngineError("esp-emu: the firmware lets the SPI controller drive chip select; with several parts on "
                              "one bus Simora cannot tell which one is meant (drive chip select as a GPIO)")
        if own:
            link.tell(f"C GPIO{selects[0]} 1", ns)
            link.tell(f"C GPIO{selects[0]} 0", ns)
        head = b"".join(fields(t[k]).get(3, b"") for k in (6, 7) if k in t) + bytes(t.get(8, 0) // 8)
        tx, n = t.get(3, b""), t.get(4, 0)
        out = head + tx + bytes(max(0, n - len(tx)))
        got = bytes.fromhex(self._ask(link, "X " + out.hex(" "), ns)) if out else b""
        if own and not t.get(12):       # not SPI_TRANS_CS_KEEP_ACTIVE
            link.tell(f"C GPIO{selects[0]} 1", ns)
        return got[len(head):len(head) + n]

    # --- pins ---
    def line_id(self, name: str) -> str:
        return str(parse(name, "esp-emu"))

    def _drive_at(self, pin: int, level: int, chip_ns: int):
        self._send(num(1, chip_ns) + sub(6, num(1, pin) + num(2, 1 if level else 0)))

    def drive(self, name: str, level: int, at: float | None = None):
        pin = parse(name, "esp-emu")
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

    def close(self):
        for link in list(self.links.values()) + [s[0] for s in self.spi.values()]:
            link.close()
        if self.sock:
            self.sock.close()
        self.proc.kill()
        self.proc.wait(timeout=10)
        self.log.close()
        self._raw.close()


def _free_ports(n: int) -> list:
    socks = [socket.socket() for _ in range(n)]
    try:
        for s in socks:
            s.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in socks]
    finally:
        for s in socks:
            s.close()
