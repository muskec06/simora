# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Simple parts on an I/O expander's pins instead of the board's (plan S3-10a): {"name": "lamp", "type": "led",
"on": "io.GPA0"} puts an LED on pin GPA0 of the MCP23017 part `io`. The session reads the expander model's own
state every slice (the firmware talks to the chip over I2C as before) and turns it into the part's state; an input
part's level goes into the model's outside levels. From the datasheets:

  PCF8574 (NXP rev. 5, 8.1-8.2): P0..P7 quasi-bidirectional; a latch bit 0 sinks (the pin reads 0), a 1 is a weak
          pull-up that an outside 0 overrides. An LED from 3V3 through a resistor to the pin lights on a 0.
  MCP23017 / MCP23S17 (Microchip DS20001952C): GPA0..7, GPB0..7; IODIR bit 0 = output driving OLAT, 1 = input
          (not driven). MCP23008 (DS21919): GP0..GP7, the same registers with one port.
  PCA9555 (NXP) / TCA9555 (TI): P00..P07, P10..P17; configuration bit 0 = output driving the output register.
  PCA9685 (NXP rev. 4, 7.3): LED0..LED15 PWM outputs; ON/OFF counts of 4096 per period, bit 4 of LEDn_ON_H full on,
          of LEDn_OFF_H full off (wins), MODE1.SLEEP stops the outputs, MODE2.INVRT inverts them, period from
          PRE_SCALE: f = 25 MHz / (4096 x (PRE_SCALE + 1)) with the internal oscillator (7.3.5).

The interrupt outputs are model lines (INT_LINE): a part's "int": true wires one to a board pin.
"""
PCF8574 = [f"P{i}" for i in range(8)]
MCP23017 = [f"GP{p}{i}" for p in "AB" for i in range(8)]
PCA9685 = [f"LED{i}" for i in range(16)]
MCP23008 = [f"GP{i}" for i in range(8)]
PCA9555 = [f"P{p}{i}" for p in "01" for i in range(8)]
PINS = {"pcf8574": PCF8574, "mcp23017": MCP23017, "mcp23s17": MCP23017, "mcp23008": MCP23008,
        "pca9555": PCA9555, "tca9555": PCA9555, "pca9685": PCA9685}
MCP = ("mcp23017", "mcp23s17", "mcp23008")
INT_LINE = {"pcf8574": "int", "mcp23017": "inta", "mcp23s17": "inta", "mcp23008": "int",   # the model line the
            "pca9555": "int", "tca9555": "int",                                          # workbench's "int" wires
            "xpt2046": "penirq"}                                                        # (a touch controller's too)
DIGITAL = ("led", "relay", "buzzer", "button", "pir")   # parts a GPIO expander pin can take
PWM = ("led", "servo", "fan")                           # parts a PCA9685 channel can take
OSC_HZ = 25_000_000                                     # PCA9685 internal oscillator


def parse(on: str) -> tuple[str, str]:
    part, _, pin = str(on).partition(".")
    if not part or not pin:
        raise ValueError(f"on: {on!r} is not <expander part>.<pin>, e.g. io.GPA0")
    return part, pin.upper()


def check(model: str, pin: str, ptype: str) -> str | None:
    if model not in PINS:
        return f"{model} is not an I/O expander ({', '.join(PINS)})"
    if pin not in PINS[model]:
        return f"{model} has pins {PINS[model][0]}..{PINS[model][-1]}, not {pin}"
    allowed = PWM if model == "pca9685" else DIGITAL
    if ptype not in allowed:
        return f"a {ptype} cannot go on a {model} pin ({', '.join(allowed)} can)"
    return None


def index(model: str, pin: str) -> int:
    """The pin's number as the chip's registers count it (MCP23017: GPA0..GPB7 = 0..15)."""
    return PINS[model].index(pin)


def level(m, model: str, pin: str) -> int | None:
    """The level the chip drives on a digital pin, None while it does not drive (an input)."""
    i = index(model, pin)
    if model == "pcf8574":
        return m.latch >> i & 1 & (int(m.inputs.get("pins", 255)) >> i)
    port, bit = divmod(i, 8)
    if model in MCP:
        if m.regs[m.at(0, port)] >> bit & 1:   # IODIR: input
            return None
        return m.regs[m.at(10, port)] >> bit & 1   # OLAT
    if model in ("pca9555", "tca9555"):
        if m.reg8[6 + port] >> bit & 1:   # configuration: input
            return None
        return m.reg8[2 + port] >> bit & 1   # output register
    raise ValueError(model)


def pwm(m, pin: str) -> tuple[float, float]:
    """(duty %, Hz) of a PCA9685 channel as the pin carries it."""
    i = index("pca9685", pin)
    r = m.regs
    hz = OSC_HZ / (4096 * (r[0xFE] + 1))
    if r[0x00] & 0x10:   # MODE1.SLEEP: the oscillator stops, the outputs too
        duty = 0.0
    else:
        on_l, on_h, off_l, off_h = r[6 + 4 * i: 10 + 4 * i]
        if off_h & 0x10:
            duty = 0.0
        elif on_h & 0x10:
            duty = 100.0
        else:
            on, off = (on_h & 0x0F) << 8 | on_l, (off_h & 0x0F) << 8 | off_l
            duty = ((off - on) % 4096) / 4096 * 100
    if r[0x01] & 0x10:   # MODE2.INVRT
        duty = 100.0 - duty
    return round(duty, 2), round(hz, 2)


def drive(m, model: str, pin: str, value: int):
    """An input part pulls the pin: its level goes into the model's outside levels."""
    i = index(model, pin)
    if model == "pcf8574":
        cur = int(m.inputs.get("pins", 255))
        m.set_input("pins", float(cur | 1 << i if value else cur & ~(1 << i)))
    elif model in MCP or model in ("pca9555", "tca9555"):
        port, bit = divmod(i, 8)
        key = {"mcp23008": "gp", "pca9555": f"port{port}", "tca9555": f"port{port}"}.get(model, "gpb" if port else "gpa")
        cur = int(m.inputs.get(key, 255))
        m.set_input(key, float(cur | 1 << bit if value else cur & ~(1 << bit)))
    else:
        raise ValueError(f"{model} pins are outputs")
