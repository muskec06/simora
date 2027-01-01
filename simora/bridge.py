# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Serves a device model to an engine's socket peripheral (protocol in engines/SocketI2C.cs) and keeps
a trace of bus transactions in Verino's replay-script syntax, each tagged with virtual time."""
import copy
import socket
import socketserver
import threading


def lines_suffix(parts) -> str:
    """" L <pin> <level> ..." for the wired lines of these parts that changed while the transfer was handled
    (the caller holds the lock). The engine drives them on the same bus cycle (QEMU patch 0008, Renode
    SocketI2C/SocketSPI); the runner's slice loop drives what changes between transfers. "<level>+<ns>": the line
    takes the level that much later (a conversion that ends, BUSY that falls), unless the pin is told again before."""
    out = []
    for p in parts:
        if p.line_pins:
            out += [f"{p.line_pins[k]} {v}" for k, v in p.model.line_changes() if k in p.line_pins]
            out += [f"{p.line_pins[k]} {v}+{ns}" for k, v, ns in p.model.line_plans() if k in p.line_pins]
    return " L " + " ".join(out) if out else ""


class ModelServer:
    def __init__(self, model, address: int, clock):
        self.start_s = 0.0   # when the engine that connects was powered up, in the run's time
        self.model, self.address, self.clock = model, address, clock   # model: a device or an i2cmux.Router
        self.line_pins = {}   # model line -> the engine's pin id (runner): changes ride on the answers
        self.trace = []   # (virtual seconds, line)
        self.lock = threading.Lock()
        self.pending = None      # a write whose end the engine has not told
        self.wires = None        # an I2cWires when the firmware drives the bus by hand
        self.addressed = False   # the firmware asked its address, if only to see whether it is there
        self.top_hz = 0          # the fastest clock it was addressed with, and one above what it takes
        self.too_fast = None
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # one round trip per byte
                super().setup()

            def handle(self):
                outer.pending = None
                for raw in self.rfile:
                    text, _, ns = raw.decode().strip().partition(" @")   # the engine's virtual time of this bus event, in ns (strict models)
                    self.wfile.write((outer.command(text, int(ns or 0)) + "\n").encode())
                    self.wfile.flush()

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def command(self, text: str, ns: int = 0) -> str:
        """The answer to one line of an engine (engines/SocketI2C.cs)."""
        cmd, _, rest = text.partition(" ")
        answer = "OK"
        with self.lock:
            if ns:
                self.model.now = max(self.model.now, self.start_s + ns / 1e9)
            self.addressed |= cmd in ("S", "A", "R", "W")
            if cmd in ("R", "W") and self.model.signals:
                self.model.follow()
            if cmd not in ("R", "A") and self.pending is not None:   # no stop condition from Renode 1.15.3: a write ends at the next command
                if len(self.pending) > 1:
                    self.log("W %02X " % self.address + " ".join(f"{b:02X}" for b in self.pending))
                self.pending = None
            if cmd == "W":
                self.pending = bytes(int(h, 16) for h in rest.split())
                self.model.i2c_write(self.pending)
            elif cmd == "R":
                data = self.model.i2c_read(int(rest))
                answer = " ".join(f"{b:02X}" for b in data)
                reg = f"{self.pending[0]:02X} " if self.pending is not None and len(self.pending) == 1 else ""
                self.log(f"R {self.address:02X} {reg}> {answer}")
                self.pending = None
            elif cmd in ("S", "A") and self.fast(rest):   # "S <Hz>": addressed faster than its data sheet allows
                answer = "NACK"
                self.log(f"N {self.address:02X} (clocked at {self.too_fast} Hz)")
            elif cmd == "A":   # a read is addressed: the model may NACK it (QEMU bridge)
                if self.model.i2c_read_nack():
                    answer = "NACK"
                    self.log(f"N {self.address:02X} (read refused)")
            elif cmd == "S":   # a write is addressed: nothing may answer (a closed mux channel)
                if self.model.i2c_write_nack():
                    answer = "NACK"
                    self.log(f"N {self.address:02X} (write refused)")
                elif self.model.i2c_refused:   # the engine refuses the last byte of this write
                    answer = "OK N " + self.model.i2c_refused.hex().upper()
            elif cmd == "F":
                self.model.i2c_stop()
            elif cmd == "RESET":
                self.pending = None   # the chip restarted: the part has its own power and goes on
            else:
                answer = "ERR unknown command"
            return answer + lines_suffix([self])

    def fast(self, hz: str) -> bool:
        """A transfer at this clock rate (empty or 0: not known) reaches a part that does not take it. The engines compute the rate from the
        unit's registers, without the time of the edges; who works out the registers leaves that time to them, 640 + 20 ns at 100 kHz, 250 +
        100 ns at 400 kHz and 60 + 100 ns at 1 MHz (I2C_Charac in twi.c of the STM32 Arduino core). So the limit is the rate without the edges
        and 4 % (that core's choice at 80 MHz is 3.9 % over), or 10 % where that is more. A part behind a multiplexer is not checked."""
        rate, most = int(hz or 0), getattr(self.model, "i2c_max_hz", 0)
        self.top_hz = max(self.top_hz, rate)
        edges = 660e-9 if most <= 100_000 else 350e-9 if most <= 400_000 else 160e-9 if most <= 1_000_000 else 0
        if not (most and rate > max(1.1 * most, 1.04 / (1 / most - edges)) and self.model.strict):
            return False
        self.too_fast = rate
        return True

    def log(self, line: str):
        self.trace.append((self.clock(), line))

    def set_input(self, name: str, value: float):
        with self.lock:
            self.model.set_input(name, value)

    def close(self):
        if self.wires:
            self.wires.close()
        self.server.shutdown()
        self.server.server_close()


class I2cWires:
    """An I2C bus on two pins that the firmware drives by hand (`bus: i2c` with `pins: {sda, scl}`). The engine follows the edges (QEMU patch 0035
    i2cw_update, PinParts.cs I2cEdge) and asks here, each line with " @<virtual ns>":
      "WIRES"        -> "<sda> <scl>"   the engine's pin numbers (QEMU)
      "W <hex> <s>"  -> "1" | "0"       a byte from the firmware, s = 1: the first after START (address and direction); 1: acknowledged
      "R"            -> "<hex>"         the byte that a part sends next
      "P"            -> "OK"            STOP
      "RESET"        -> "OK"            the chip restarted
    The parts are the bus's ModelServers, addressed by the same lines as an I2C unit's (SocketI2C.cs)."""

    def __init__(self, pins: dict):
        self.pins, self.wiring = pins, ""   # wiring: set by the engine
        self.parts, self.nobody = {}, []    # address -> ModelServer; addresses that nobody has
        self.part, self.data, self.closed = None, [], False
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                super().setup()

            def handle(self):
                outer.part, outer.data = None, []
                for raw in self.rfile:
                    text, _, ns = raw.decode().strip().partition(" @")
                    self.wfile.write((outer.command(text, int(ns or 0)) + "\n").encode())
                    self.wfile.flush()

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def name(self) -> str:
        return f"{self.pins['sda']}/{self.pins['scl']}"

    def command(self, text: str, ns: int = 0) -> str:
        cmd, *rest = text.split()
        if cmd == "WIRES":
            return self.wiring
        if cmd == "R":
            return self.part.command("R 1", ns)[:2] if self.part else "FF"
        if cmd == "W" and rest[1] == "0":
            if self.part:
                self.data.append(rest[0])
            return "1" if self.part and bytes.fromhex("".join(self.data)) != (self.part.model.i2c_refused or None) else "0"
        if self.part and self.data:       # START again, STOP: the write before it is whole
            self.part.command("W " + " ".join(self.data), ns)
        self.data = []
        if cmd != "W":
            if self.part:
                self.part.command("F" if cmd == "P" else "RESET", ns)
            self.part = None
            return "OK"
        byte = int(rest[0], 16)
        self.part = self.parts.get(byte >> 1)
        if not self.part and 0x08 <= byte >> 1 <= 0x77 and byte >> 1 not in self.nobody:
            self.nobody.append(byte >> 1)
        if self.part and self.part.command("A" if byte & 1 else "S", ns).startswith("NACK"):
            self.part = None
        return "1" if self.part else "0"

    def close(self):
        if not self.closed:
            self.closed = True
            self.server.shutdown()
            self.server.server_close()


class SpiPart:
    """One device on an SPI bus: its model, its trace (one line per chip-select cycle) and its inputs."""

    def __init__(self, name: str, cs: str, model, lock):
        self.name, self.cs, self.model, self.lock = name, cs, model, lock
        self.line_pins = {}   # model line -> the engine's pin id (see lines_suffix)
        self.trace = []   # (virtual seconds, "T <mosi hex> > <miso hex>")
        self.selected = False
        self.driven_high = False   # a chip select counts once the firmware drove it high (see chip_select)
        self.mosi, self.miso = bytearray(), bytearray()
        self.late_in = self.late_out = 1   # the bit that is still on the line, with a wrong clock mode
        self.wrong_mode = None   # the last clock mode the part does not take
        self.top_hz = 0          # the fastest clock it heard, and the first one above what it takes
        self.too_fast = None

    def set_input(self, name: str, value: float):
        with self.lock:
            self.model.set_input(name, value)

    def close(self):
        pass   # the bus server owns the socket


def wire_edges(model) -> str:
    """How a part on wires that the firmware drives by hand hears its clock: one letter for a clock that is low when the
    part is selected, one for a clock that is high. r: it samples when the clock rises and changes its output when it
    falls; f: the other way round; F: every fall moves on to the next bit (a part of mode 0 whose clock idles high
    loses its first bit, as on a board). "-": not a chip select but a display's D/C pin."""
    out = ""
    for cpol in (0, 1):
        own = [m for m in model.SPI_MODES if m >> 1 == cpol]
        mode = (own or list(model.SPI_MODES))[0]
        rise = (mode >> 1) == (mode & 1)
        out += "F" if not own and mode == 0 else "r" if rise else "f"
    return out


class SpiBusServer:
    """Serves the devices of one SPI bus to an engine's socket peripheral, routed by chip-select pin.

    Protocol (engines/SocketSPI.cs, QEMU hw/ssi/simora_spi_bridge.c), one line each:
      "C <pin> <level>"  no answer   a chip-select pin of a part changed (0 selects)
    Each line may end in " @<ns>", the engine's virtual time (QEMU), which strict models read as `now`.
      "X <hex bytes>"    -> "<hex>"  bytes clocked out on MOSI; the answer has as many bytes from MISO
      "M <0-3> [<Hz>]"   no answer   the clock mode (CPOL << 1 | CPHA) and rate of the bytes from here on (0: not known)
      "RESET"            -> "OK"
    Wires that the firmware drives by hand (software SPI; the engine counts the clock edges, QEMU patch 0033 and
    PinParts.cs WireEdge):
      "WIRES"            -> "<sck> <mosi> <miso> <pin>:<edges> ..."  the pins (-1: not wired) and wire_edges() of each select
      "P <n> <bits>"     -> "<hex> <0|1>"  the byte the parts will answer, when n bits of the firmware's byte are known;
                                         1: it hangs on bits that are still to come, so ask again after each
      "W <hex> <hex>"    -> as P 0 0   a whole byte came in and this one was answered; then the next answer
    Chip-select lines carry no answer: the engine sends them in order with the bytes, so the next X
    already sees the new selection, at no extra round trip. With nothing selected MISO reads FFh.

    A chip select that the firmware has not yet driven high is taken as pulled up, as on a board: engines
    report a pin's output latch (0 after reset) before the firmware made it an output, which would select
    every part on the bus at once (seen on Renode's STM32: the ADC answered during the flash's ID read).
    """

    wires = None    # {"sck": pin, "mosi": pin, "miso": pin} of a bus that the firmware drives by hand (runstart.py)
    wiring = ""     # the same for the engine that asks "WIRES"

    def __init__(self, parts: list, clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.start_s = 0.0   # when the engine that connects was powered up, in the run's time
        self.mode = None     # the clock mode, None until an engine tells it
        self.hz = 0          # and its rate, 0 while it is not known
        self.by_cs, self.by_dc = {}, {}
        for name, cs, m in parts:
            self.by_cs[cs] = SpiPart(name, cs, m, self.lock)
            if getattr(m, "dc_pin", None):   # display controllers: the D/C pin selects command or data bytes
                self.by_dc[m.dc_pin] = m
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                super().setup()

            def handle(self):
                for raw in self.rfile:
                    text = raw.decode().strip()
                    ns = None
                    if " @" in text:   # engine's virtual time of this bus event, in ns (strict models)
                        text, _, ns = text.rpartition(" @")
                    cmd, _, rest = text.partition(" ")
                    with outer.lock:
                        if ns is not None:
                            for p in outer.by_cs.values():
                                p.model.now = max(p.model.now, outer.start_s + int(ns) / 1e9)
                        if cmd == "C":
                            pin, _, level = rest.partition(" ")
                            outer.chip_select(pin, level.strip() == "1")
                            continue
                        if cmd == "M":
                            mode, _, hz = rest.partition(" ")
                            outer.mode, outer.hz = int(mode), int(hz or 0)
                            continue
                        if cmd == "X":
                            answer = " ".join(f"{b:02X}" for b in outer.exchange(bytes.fromhex(rest)))
                            answer += lines_suffix(outer.by_cs.values())
                        elif cmd == "A":   # a read is addressed: the model may NACK it (QEMU bridge)
                            if outer.model.i2c_read_nack():
                                answer = "NACK"
                                outer.log(f"N {outer.address:02X} (read refused)")
                        elif cmd == "P":
                            n, _, bits = rest.partition(" ")
                            answer = outer.ahead(int(n), int(bits or 0))
                        elif cmd == "W":
                            got, _, told = rest.partition(" ")
                            outer.exchange(bytes.fromhex(got), bytes.fromhex(told))
                            answer = outer.ahead()
                        elif cmd == "WIRES":
                            answer = outer.wiring
                        elif cmd == "RESET":
                            for pin, p in outer.by_cs.items():   # the chip restarted: its selects float up, the parts go on
                                if p.selected:
                                    outer.chip_select(pin, True)
                                p.driven_high = False
                            answer = "OK"
                        else:
                            answer = "ERR unknown command"
                    self.wfile.write((answer + "\n").encode())
                    self.wfile.flush()

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chip_select(self, pin: str, high: bool):
        if pin in self.by_dc:
            self.by_dc[pin].dc = 1 if high else 0
            return
        p = self.by_cs.get(pin)
        if p is None:
            return
        if high:
            p.driven_high = True
        if not p.driven_high or p.selected == (not high):
            return
        if not high:
            p.selected = True
            p.mosi, p.miso = bytearray(), bytearray()
            p.late_in = p.late_out = 1
            if p.model.signals:
                p.model.follow()
            p.model.spi_select()
            return
        p.selected = False
        p.model.spi_deselect()
        if p.mosi:
            p.trace.append((self.clock(), "T " + p.mosi.hex(" ").upper() + " > " + p.miso.hex(" ").upper()))

    def ahead(self, n: int = 0, bits: int = 0) -> str:
        """The answer to the byte that begins, asked from a copy of each selected part: on wires the first bit is due before
        the firmware's byte is in. n bits of that byte are known. A part drives a bit before it samples the one of the same
        clock, so bits that are not in yet cannot change it (tests/test_wires.py holds every model to that)."""
        r, late = 0xFF, 0
        for p in self.by_cs.values():
            if p.selected:
                r &= copy.deepcopy(p.model).spi_exchange(bits << 8 - n & 0xFF) & 0xFF
                late |= p.model.SPI_ANSWERS_WITHIN
        return f"{r:02X} {int(late)}"

    def exchange(self, data: bytes, told: bytes = b"") -> bytes:
        """told: what the parts have already answered, on wires; the trace shows that."""
        sel = [p for p in self.by_cs.values() if p.selected]
        out = bytearray()
        for b in data:
            r = 0xFF
            for p in sel:          # two devices selected at once: open-drain-like AND of their outputs
                seen, wrong = b, self.mode is not None and self.mode not in p.model.SPI_MODES
                p.top_hz = max(p.top_hz, self.hz)
                if wrong:          # each side samples on the edge at which the other changes the line: every bit one clock late
                    p.wrong_mode = self.mode
                elif p.model.strict and self.hz > p.model.spi_max_hz * 1.02 > 0:   # a clock tolerance of 2 %; what a real part does is open
                    p.too_fast, wrong = self.hz, True
                if wrong:
                    seen, p.late_in = p.late_in << 7 | b >> 1, b & 1
                said = p.model.spi_exchange(seen) & 0xFF
                if wrong:
                    said, p.late_out = p.late_out << 7 | said >> 1, said & 1
                r &= said
                p.mosi.append(seen)
            for p in sel:
                p.miso.append(told[len(out)] if told else r)
            out.append(r)
        return bytes(out)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
