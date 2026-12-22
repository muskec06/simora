# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""TM1637 LED display driver as a gpio part, from the Titan Micro TM1637 datasheet (two-wire interface):

  start:  DIO falls while CLK is high          stop: DIO rises while CLK is high
  data:   DIO changes while CLK is low, the chip reads it on CLK rising, least significant bit first
  ACK:    after the eighth bit the chip pulls DIO low for one more clock (the ninth); the firmware lets DIO go
  0x40 | b2 b1 b0   data command: b2 = 1 fixed address, 0 auto increment; b1 b0 = 00 write display data
  0xC0 | addr       address command (C0H..C5H, grid 1..6); the data bytes of the same frame follow it
  0x80 | b3 b2..b0  display control: b3 = display on, b2..b0 = pulse width 1/16, 2/16, 4/16, 10/16 .. 14/16
  segment byte:     bit 0..6 = a..g, bit 7 = the grid's decimal point (on many 4-digit clock modules the
                    second grid's bit 7 is wired to the colon instead)

The firmware's CLK and DIO levels arrive in the engine's order, like the 74HC595's. The engines answer the ACK
(QEMU patch 0004 `tm_ack`, PinParts.cs `ArmTm1637`): DIO low from the eighth to the ninth falling clock of every
byte, so a firmware that reads it sees the chip acknowledge; one that does not release DIO for the ninth clock is
decoded one bit off and shows garbage, as a real chip would. Not modelled: key scan reads (data command b1 = 1),
test mode, timing (the datasheet's clock limit is far above what QEMU and Renode produce).
"""
from .panel import FONT

KINDS = {"tm1637": {"clk": "out", "dio": "out"}}
DEFAULTS = {"digits": 4}
DUTY = ("1/16", "2/16", "4/16", "10/16", "11/16", "12/16", "13/16", "14/16")   # display control b2..b0
SEGMENTS = "abcdefg"


def params(p: dict | None) -> dict:
    return {**DEFAULTS, **(p or {})}


def check(p: dict) -> str | None:
    if not isinstance(p["digits"], int) or not 1 <= p["digits"] <= 6:
        return "digits must be 1..6 (the TM1637 has six grids)"
    return None


def digit(byte: int) -> dict:
    lit = "".join(s for i, s in enumerate(SEGMENTS) if byte >> i & 1)
    return {"segments": lit + ("." if byte & 0x80 else ""), "char": FONT.get(lit, "?"), "dp": bool(byte & 0x80)}


class Tm1637:
    def __init__(self, p: dict | None = None):
        self.p = params(p)
        self.level = {"clk": 1, "dio": 1}   # both lines idle high (the module's pull-ups)
        self.grid = [0] * 6
        self.on = False                     # the display is off until a display control command turns it on
        self.pulse = 0
        self.auto = True
        self.frame = None                   # the bytes of the frame in progress, None outside a frame
        self.bits = 0                       # clocks seen in the current byte, ACK included (0..8)
        self.byte = 0
        self.frames = 0                     # frames ended by a stop
        self.bad = 0                        # frames with an unknown command byte

    def edge(self, at: float, role: str, level: int):
        level = 1 if level else 0
        was = self.level[role]
        self.level[role] = level
        if level == was:
            return
        if role == "dio" and self.level["clk"]:
            if not level:                     # start
                self.frame, self.bits, self.byte = [], 0, 0
            elif self.frame is not None:      # stop: complete bytes only, a partial one is dropped
                self._run(self.frame)
                self.frame = None
            return
        if role == "clk" and level and self.frame is not None:
            if self.bits < 8:
                self.byte |= self.level["dio"] << self.bits
                self.bits += 1
            else:                             # the ninth clock: the chip's ACK, the byte is complete
                self.frame.append(self.byte)
                self.bits, self.byte = 0, 0

    def _run(self, frame: list[int]):
        self.frames += 1
        if not frame:
            return
        cmd, data = frame[0], frame[1:]
        if cmd & 0xC0 == 0x40 and not data:
            self.auto = not cmd & 0x04
        elif cmd & 0xC0 == 0xC0:
            addr = cmd & 0x0F
            for b in data:
                if addr < 6:
                    self.grid[addr] = b
                if self.auto:
                    addr += 1
        elif cmd & 0xC0 == 0x80 and not data:
            self.on, self.pulse = bool(cmd & 0x08), cmd & 0x07
        else:
            self.bad += 1

    def state(self) -> dict:
        digits = [digit(b) for b in self.grid[:self.p["digits"]]]
        return {"on": self.on, "duty": DUTY[self.pulse], "text": "".join(d["char"] + ("." if d["dp"] else "") for d in digits),
                "digits": digits, "frames": self.frames, "bad_frames": self.bad}
