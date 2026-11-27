"""MCP23017 behaviour (Microchip DS20001952C), IOCON.BANK = 0.

GPIO (0x12/0x13) reads the pins: an input pin (IODIR bit 1) shows the level the scenario puts on it (`gpa` and
`gpb`, default all high) XOR IPOL; an output pin shows its latch (OLAT). A write to GPIO writes OLAT. Pull-ups
(GPPU) are 100 k and only matter for a floating pin: this model's pins are never floating, so GPPU is stored
and has no effect. Interrupt-on-change (GPINTEN, INTCON, DEFVAL, INTF, INTCAP) and the INT pins are NOT
modelled, nor is IOCON.SEQOP: the register pointer always increments.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

IODIR, IPOL, GPIO, OLAT = 0x00, 0x02, 0x12, 0x14


class Mcp23017(RegisterDevice):
    def on_reset(self):
        self.inputs.setdefault("gpa", 255.0)
        self.inputs.setdefault("gpb", 255.0)

    def _pins(self, port: int) -> int:
        ext = int(self.inputs["gpa" if port == 0 else "gpb"]) & 0xFF
        d = self.regs[IODIR + port]
        pol = self.regs[IPOL + port]
        return ((ext ^ pol) & d | self.regs[OLAT + port] & ~d) & 0xFF

    def on_read(self, addr):
        if addr in (GPIO, GPIO + 1):
            return self._pins(addr - GPIO)
        return self.regs[addr]

    def on_write(self, addr, value):
        if addr in (GPIO, GPIO + 1):
            self.regs[OLAT + addr - GPIO] = value
