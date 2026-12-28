# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Serves a device model to an engine's socket peripheral (protocol in engines/SocketI2C.cs) and keeps
a trace of bus transactions in Verino's replay-script syntax, each tagged with virtual time."""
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
        self.top_hz = 0          # the fastest clock it was addressed with, and one above what it takes
        self.too_fast = None
        outer = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # one round trip per byte
                super().setup()

            def handle(self):
                pending = None

                def flush_write():
                    nonlocal pending
                    if pending is not None and len(pending) > 1:
                        outer.log("W %02X " % outer.address + " ".join(f"{b:02X}" for b in pending))
                    pending = None

                for raw in self.rfile:
                    text = raw.decode().strip()
                    if " @" in text:   # engine's virtual time of this bus event, in ns (strict models)
                        text, _, ns = text.rpartition(" @")
                        with outer.lock:
                            outer.model.now = max(outer.model.now, outer.start_s + int(ns) / 1e9)
                    cmd, _, rest = text.partition(" ")
                    answer = "OK"
                    with outer.lock:
                        if cmd in ("R", "W") and outer.model.signals:
                            outer.model.follow()
                        if cmd not in ("R", "A"):
                            flush_write()   # no stop condition from Renode 1.15.3: a write ends at the next command
                        if cmd == "W":
                            pending = bytes(int(h, 16) for h in rest.split())
                            outer.model.i2c_write(pending)
                        elif cmd == "R":
                            data = outer.model.i2c_read(int(rest))
                            answer = " ".join(f"{b:02X}" for b in data)
                            reg = f"{pending[0]:02X} " if pending is not None and len(pending) == 1 else ""
                            outer.log(f"R {outer.address:02X} {reg}> {answer}")
                            pending = None
                        elif cmd in ("S", "A") and outer.fast(rest):   # "S <Hz>": addressed faster than its data sheet allows
                            answer = "NACK"
                            outer.log(f"N {outer.address:02X} (clocked at {outer.too_fast} Hz)")
                        elif cmd == "A":   # a read is addressed: the model may NACK it (QEMU bridge)
                            if outer.model.i2c_read_nack():
                                answer = "NACK"
                                outer.log(f"N {outer.address:02X} (read refused)")
                        elif cmd == "S":   # a write is addressed: nothing may answer (a closed mux channel)
                            if outer.model.i2c_write_nack():
                                answer = "NACK"
                                outer.log(f"N {outer.address:02X} (write refused)")
                        elif cmd == "F":
                            outer.model.i2c_stop()
                        elif cmd == "RESET":
                            pending = None   # the chip restarted: the part has its own power and goes on
                        else:
                            answer = "ERR unknown command"
                        answer += lines_suffix([outer])
                    self.wfile.write((answer + "\n").encode())
                    self.wfile.flush()

        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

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


class SpiBusServer:
    """Serves the devices of one SPI bus to an engine's socket peripheral, routed by chip-select pin.

    Protocol (engines/SocketSPI.cs, QEMU hw/ssi/simora_spi_bridge.c), one line each:
      "C <pin> <level>"  no answer   a chip-select pin of a part changed (0 selects)
    Each line may end in " @<ns>", the engine's virtual time (QEMU), which strict models read as `now`.
      "X <hex bytes>"    -> "<hex>"  bytes clocked out on MOSI; the answer has as many bytes from MISO
      "M <0-3> [<Hz>]"   no answer   the clock mode (CPOL << 1 | CPHA) and rate of the bytes from here on (0: not known)
      "RESET"            -> "OK"
    Chip-select lines carry no answer: the engine sends them in order with the bytes, so the next X
    already sees the new selection, at no extra round trip. With nothing selected MISO reads FFh.

    A chip select that the firmware has not yet driven high is taken as pulled up, as on a board: engines
    report a pin's output latch (0 after reset) before the firmware made it an output, which would select
    every part on the bus at once (seen on Renode's STM32: the ADC answered during the flash's ID read).
    """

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

    def exchange(self, data: bytes) -> bytes:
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
                p.miso.append(r)
            out.append(r)
        return bytes(out)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
