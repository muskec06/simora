"""74HC595 shift register as a gpio part (plan S3-09c), from TI's SN74HC595 datasheet (function table):

  SRCLK rising: the shift register moves one stage, QA <- SER, QB <- QA, ..., QH <- QG (QH' is QH)
  RCLK rising:  the storage register (the outputs QA..QH) takes the shift register
  OE low:       outputs on; SRCLR low clears the shift register. Here OE is tied to GND and SRCLR to VCC
                (the wiring list says so), so both are not pins of the part.

The firmware's edges arrive with their virtual times; the part decodes them in time order across its three
pins, like a stepper's STEP/DIR. Setup and hold times (tens of ns at 2 V) are not checked: QEMU and Renode put
pin changes at instruction times, far apart for the chip. Not modelled: cascading through QH', OE and SRCLR
as pins, the outputs' drive strength.

The outputs drive 8 LEDs (`drives: leds`) or one 7-segment digit (`drives: sevenseg`, QA..QG -> a..g,
QH -> dp, with `common` cathode or anode), which the page draws.
"""
KINDS = {"shift595": {"ser": "out", "srclk": "out", "rclk": "out"}}
DEFAULTS = {"drives": "leds", "common": "cathode"}


def params(p: dict | None) -> dict:
    return {**DEFAULTS, **(p or {})}


def check(p: dict) -> str | None:
    if p["drives"] not in ("leds", "sevenseg"):
        return "drives must be leds or sevenseg"
    if p["common"] not in ("cathode", "anode"):
        return "common must be cathode or anode"
    return None


class ShiftReg:
    def __init__(self, p: dict | None = None):
        self.p = params(p)
        self.level = {"ser": 0, "srclk": 0, "rclk": 0}
        self.shift = 0     # bit i = stage Q(A+i) of the shift register
        self.out = 0       # the storage register: what QA..QH show
        self.clocks = 0    # SRCLK rising edges
        self.latches = 0   # RCLK rising edges

    def edge(self, at: float, role: str, level: int):
        rising = level and not self.level.get(role)
        self.level[role] = level
        if not rising:
            return
        if role == "srclk":
            self.shift = ((self.shift << 1) & 0xFF) | (1 if self.level["ser"] else 0)
            self.clocks += 1
        elif role == "rclk":
            self.out = self.shift
            self.latches += 1

    def state(self) -> dict:
        s = {"q": self.out, "bits": format(self.out, "08b"), "clocks": self.clocks, "latches": self.latches}
        if self.p["drives"] == "sevenseg":   # QA..QG -> a..g, QH -> dp
            from .panel import sevenseg_state
            levels = {seg: self.out >> i & 1 for i, seg in enumerate(("a", "b", "c", "d", "e", "f", "g", "dp"))}
            s.update(sevenseg_state({"common": self.p["common"]}, levels))
        return s
