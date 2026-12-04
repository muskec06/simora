"""MCP23017 behaviour (Microchip DS20001952C), IOCON.BANK = 0.

GPIO (0x12/0x13) reads the pins: an input pin (IODIR bit 1) shows the level the scenario puts on it (`gpa` and
`gpb`, default all high) XOR IPOL; an output pin shows its latch (OLAT). A write to GPIO writes OLAT. Pull-ups
(GPPU) are 100 k and only matter for a floating pin: this model's pins are never floating, so GPPU is stored
and has no effect. IOCON is one register at 0x0A and 0x0B.

Interrupt-on-change (section 3.6): an input pin with its GPINTEN bit set flags INTF when it changes
(INTCON bit 0) or when it differs from its DEFVAL bit (INTCON bit 1); output pins do not. The first flag
of a port captures the port into INTCAP; INTF and INTCAP stay as they are until a read of that port's GPIO
or INTCAP clears them. A pin compared with DEFVAL that still differs flags again at once. INTA and INTB
follow their port's INTF (IOCON.MIRROR: both follow either); active low, or high with IOCON.INTPOL, or open
drain (IOCON.ODR: active low, released reads 1, the pull-up's level). Not modelled: IOCON.SEQOP (the
register pointer always increments), BANK = 1, HAEN.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

IODIR, IPOL, GPINTEN, DEFVAL, INTCON, IOCON, INTF, INTCAP, GPIO, OLAT = 0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0E, 0x10, 0x12, 0x14
MIRROR, ODR, INTPOL = 0x40, 0x04, 0x02


class Mcp23017(RegisterDevice):
    def on_reset(self):
        self.inputs.setdefault("gpa", 255.0)
        self.inputs.setdefault("gpb", 255.0)
        self.prev = [self._pins(0), self._pins(1)]
        self._lines()

    def _pins(self, port: int) -> int:
        ext = int(self.inputs["gpa" if port == 0 else "gpb"]) & 0xFF
        d = self.regs[IODIR + port]
        pol = self.regs[IPOL + port]
        return ((ext ^ pol) & d | self.regs[OLAT + port] & ~d) & 0xFF

    def _scan(self):
        """Flags the enabled input pins whose interrupt condition holds now."""
        for port in (0, 1):
            now = self._pins(port)
            en = self.regs[GPINTEN + port] & self.regs[IODIR + port]
            con = self.regs[INTCON + port]
            hit = en & (((now ^ self.regs[DEFVAL + port]) & con) | ((now ^ self.prev[port]) & ~con)) & 0xFF
            self.prev[port] = now
            if hit and not self.regs[INTF + port]:
                self.regs[INTF + port] = hit
                self.regs[INTCAP + port] = now
        self._lines()

    def _lines(self):
        io = self.regs[IOCON]
        flag = [bool(self.regs[INTF]), bool(self.regs[INTF + 1])]
        if io & MIRROR:
            flag = [flag[0] or flag[1]] * 2
        active = 0 if io & ODR else int(bool(io & INTPOL))
        for name, f in zip(("inta", "intb"), flag):
            self.set_line(name, active if f else 1 - active)

    def on_input(self, name, value):
        self._scan()

    def on_read(self, addr):
        start = getattr(self, "read_start", addr)
        if addr in (GPIO, GPIO + 1, INTCAP, INTCAP + 1) and start in (GPIO, GPIO + 1, INTCAP, INTCAP + 1):
            port = addr & 1      # a read that began at GPIO or INTCAP clears that port (not Renode's read-ahead)
            value = self._pins(port) if addr >= GPIO else self.regs[addr]
            if self.regs[INTF + port]:
                self.regs[INTF + port] = 0
                self.prev[port] = self._pins(port)
                self._scan()     # a pin still unlike DEFVAL flags again
            return value
        if addr in (GPIO, GPIO + 1):
            return self._pins(addr - GPIO)
        return self.regs[addr]

    def on_write(self, addr, value):
        if addr in (GPIO, GPIO + 1):
            self.regs[OLAT + addr - GPIO] = value
        if addr in (IOCON, IOCON + 1):
            self.regs[IOCON] = self.regs[IOCON + 1] = value
        self._scan()
