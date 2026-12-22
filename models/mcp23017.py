# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MCP23017 / MCP23S17 (Microchip DS20001952C) and MCP23008 (DS21919) behaviour, IOCON.BANK = 0.

The register set is the same for one port (MCP23008, addresses 00h..0Ah) and two (MCP23017, A and B
interleaved, 00h..15h): register k of port p is at k * ports + p.

GPIO reads the pins: an input pin (IODIR bit 1) shows the level the scenario puts on it (`gpa`/`gpb`, or `gp`
on the MCP23008, default all high) XOR IPOL; an output pin shows its latch (OLAT). A write to GPIO writes OLAT.
Pull-ups (GPPU) are 100 k and only matter for a floating pin: this model's pins are never floating, so GPPU is
stored and has no effect. On the MCP23017 IOCON is one register at 0x0A and 0x0B.

Interrupt-on-change (DS20001952C 3.6, DS21919 1.6): an input pin with its GPINTEN bit set flags INTF when it
changes (INTCON bit 0) or when it differs from its DEFVAL bit (INTCON bit 1); output pins do not. The first flag
of a port captures the port into INTCAP; INTF and INTCAP stay as they are until a read of that port's GPIO or
INTCAP clears them. A pin compared with DEFVAL that still differs flags again at once. Each port's INT line
follows its INTF (MCP23017 IOCON.MIRROR: both follow either); active low, or high with IOCON.INTPOL, or open
drain (IOCON.ODR: active low, released reads 1, the pull-up's level). On Renode's read-ahead bridge a read that
begins at GPIOA or INTCAPA runs over port B and clears it too. Not modelled: IOCON.SEQOP (the register pointer
always increments), BANK = 1.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

IODIR, IPOL, GPINTEN, DEFVAL, INTCON, IOCON, GPPU, INTF, INTCAP, GPIO, OLAT = range(11)   # register index
MIRROR, ODR, INTPOL = 0x40, 0x04, 0x02


class Mcp23x(RegisterDevice):
    PORTS = 2
    INPUTS = ("gpa", "gpb")
    LINES = ("inta", "intb")

    def at(self, reg: int, port: int = 0) -> int:
        return reg * self.PORTS + port

    def on_reset(self):
        for name in self.INPUTS:
            self.inputs.setdefault(name, 255.0)
        self.prev = [self._pins(p) for p in range(self.PORTS)]
        self._lines()

    def _pins(self, port: int) -> int:
        ext = int(self.inputs[self.INPUTS[port]]) & 0xFF
        d = self.regs[self.at(IODIR, port)]
        pol = self.regs[self.at(IPOL, port)]
        return ((ext ^ pol) & d | self.regs[self.at(OLAT, port)] & ~d) & 0xFF

    def _scan(self):
        """Flags the enabled input pins whose interrupt condition holds now."""
        for port in range(self.PORTS):
            now = self._pins(port)
            en = self.regs[self.at(GPINTEN, port)] & self.regs[self.at(IODIR, port)]
            con = self.regs[self.at(INTCON, port)]
            hit = en & (((now ^ self.regs[self.at(DEFVAL, port)]) & con) | ((now ^ self.prev[port]) & ~con)) & 0xFF
            self.prev[port] = now
            if hit and not self.regs[self.at(INTF, port)]:
                self.regs[self.at(INTF, port)] = hit
                self.regs[self.at(INTCAP, port)] = now
        self._lines()

    def _lines(self):
        io = self.regs[self.at(IOCON)]
        flag = [bool(self.regs[self.at(INTF, p)]) for p in range(self.PORTS)]
        if io & MIRROR and self.PORTS == 2:
            flag = [any(flag)] * 2
        active = 0 if io & ODR else int(bool(io & INTPOL))
        for name, f in zip(self.LINES, flag):
            self.set_line(name, active if f else 1 - active)

    def on_input(self, name, value):
        self._scan()

    def on_read(self, addr):
        clears = {self.at(GPIO, p) for p in range(self.PORTS)} | {self.at(INTCAP, p) for p in range(self.PORTS)}
        start = getattr(self, "read_start", addr)
        reg, port = divmod(addr, self.PORTS)
        if addr in clears and start in clears:   # a read that began at GPIO or INTCAP clears that port
            value = self._pins(port) if reg == GPIO else self.regs[addr]
            if self.regs[self.at(INTF, port)]:
                self.regs[self.at(INTF, port)] = 0
                self.prev[port] = self._pins(port)
                self._scan()     # a pin still unlike DEFVAL flags again
            return value
        if reg == GPIO:
            return self._pins(port)
        return self.regs[addr]

    def on_write(self, addr, value):
        reg, port = divmod(addr, self.PORTS)
        if reg == GPIO:
            self.regs[self.at(OLAT, port)] = value
        if reg == IOCON:
            for p in range(self.PORTS):
                self.regs[self.at(IOCON, p)] = value
        self._scan()


class Mcp23017(Mcp23x):
    pass


class Mcp23008(Mcp23x):
    PORTS = 1
    INPUTS = ("gp",)
    LINES = ("int",)
