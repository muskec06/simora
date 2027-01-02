# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Renode platforms for Microchip's SAM D21 (Cortex-M0+), the chip of the Arduino Zero: `platform: "samd21:ATSAMD21G18A"` in a scenario.

The units are Simora's own (engines/Samd21*.cs), written from the data sheet Atmel-42181G. simora/chipdata/samd21/pins.json is its table 6-1.
Print a platform: python -m simora.samd21 ATSAMD21G18A
"""
import json
import re
import sys
from functools import cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "chipdata" / "samd21"
SIZES = {"18": (256, 32), "17": (128, 16), "16": (64, 8), "15": (32, 4)}   # flash and SRAM in KB (data sheet, table 2-1)
DEVSEL = {"J": 0x0, "G": 0x5, "E": 0xA}                                    # DSU.DID.DEVSEL (13.13.9): J18A 0, J17A 1, ...; G18A 5; E18A 0xA
PART = re.compile(r"^(?:AT)?SAMD21([EGJ])(1[5-8])[AB]?")
# Arm's Cortex-M0+ TRM, 3.3: one cycle an instruction, two for a taken branch. So `subs; bne` takes three cycles for two instructions, and that
# loop is delayMicroseconds() of Arduino's SAMD core. Arm's 0.95 DMIPS/MHz made it a third too short: an HC-SR04 never saw its 10 us.
MIPS_PER_MHZ = 2 / 3
MIPS = MIPS_PER_MHZ * 48
FUNCTIONS = "ABCDEFGH"
# What the model has no unit for: address, its bit in PM.APBCMASK
NOT_YET = {"ac": (0x42004400, 17), "usb": (0x41005000, -1), "ptc": (0x42004C00, 19), "i2s": (0x42005000, 20), "pac0": (0x40000000, -1), "pac1": (0x41000000, -1), "pac2": (0x42000000, -1)}


def is_samd21(platform: str) -> bool:
    return str(platform).startswith("samd21:")


def part(name: str) -> dict | None:
    """Package and memory by the part number (ATSAMD21G18A); None for another name."""
    m = PART.match(re.sub(r"[^A-Z0-9]", "", name.upper()))
    if not m:
        return None
    flash, ram = SIZES[m[2]]
    return {"name": f"ATSAMD21{m[1]}{m[2]}A", "package": m[1], "flash": flash * 1024, "ram": ram * 1024, "did": 0x10010300 | DEVSEL[m[1]] + 18 - int(m[2]),
            "pins": {p for p, has in table().items() if m[1] in has["packages"]}}


def chip_of(name: str) -> str:
    """The part number for a name as a user writes it (samd21g18a, ATSAMD21G18A-AU); "" for another chip."""
    chip = part(name)
    return chip["name"] if chip else ""


@cache
def table() -> dict:
    """{pin: {"packages": "EGJ", "A": "EXTINT0", "D": "SERCOM1.0", ...}}"""
    return json.loads((DATA / "pins.json").read_text())["pins"]


def lacks(chip: dict, unit: str) -> bool:
    """TC6 and TC7 are on the 64-pin parts only, SERCOM4 and SERCOM5 not on the 32-pin ones (data sheet, table 2-1)."""
    return unit in {"J": (), "G": ("tc6", "tc7"), "E": ("tc6", "tc7", "sercom4", "sercom5")}[chip["package"]]


def signals(chip: dict | None = None) -> dict:
    """{signal: {pin: its number in PMUX}}: EXTINT2, AIN0, SERCOM0.1 (unit and pad), TCC0.3 (unit and WO)"""
    out = {}
    for pin, has in table().items():
        if chip and pin not in chip["pins"]:
            continue
        for letter, signal in has.items():
            if letter in FUNCTIONS and not (chip and lacks(chip, signal.partition(".")[0].lower())):
                out.setdefault(signal, {})[pin] = FUNCTIONS.index(letter)
    return out


def adc_channel(pin: str) -> int | None:
    m = re.fullmatch(r"AIN(\d+)", (table().get(pin) or {}).get("B", ""))
    return int(m[1]) if m else None


def setup(word) -> dict:
    """{pin: what the port has it set up as}: "input", "output" or the signal of its multiplexer. word(address) reads a register."""
    out = {}
    for port in range(2):
        at = 0x41004400 + 0x80 * port
        direction, mux, config = word(at), [word(at + 0x30 + 4 * i) for i in range(4)], [word(at + 0x40 + 4 * i) for i in range(8)]
        for n in range(32):
            pin = f"P{'AB'[port]}{n}"
            if pin not in table():
                continue
            if config[n // 4] >> 8 * (n % 4) & 1:
                out[pin] = table()[pin].get(FUNCTIONS[(mux[n // 8] >> 4 * (n % 8) & 0xF) % 8], "")
            else:
                out[pin] = "output" if direction >> n & 1 else "input"
    return out


def generate(name: str, xosc: int = 0) -> str:
    chip = part(name)
    if not chip:
        raise ValueError(f"{name} is not a part number of the SAM D21 (for example ATSAMD21G18A)")
    pins = ";".join(f"{s}=" + ",".join(f"{p[1:]}:{n}" for p, n in where.items()) for s, where in signals(chip).items())
    out = [f"// Microchip {chip['name']}, made by simora/samd21.py",
           f"flash: Memory.MappedMemory @ sysbus 0x0\n    size: {chip['flash']:#x}",
           "flashRows: Memory.MappedMemory @ sysbus 0x800000\n    size: 0x10000",   # user row, calibration, serial number
           f"sram: Memory.MappedMemory @ sysbus 0x20000000\n    size: {chip['ram']:#x}",
           "nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n    systickFrequency: 1000000\n    priorityMask: 0xC0\n    IRQ -> cpu@0",
           'cpu: CPU.CortexM @ sysbus\n    cpuType: "cortex-m0+"\n    nvic: nvic',
           f'sys: Miscellaneous.SimoraSamSys @ sysbus 0x40000400\n    nvic: nvic\n    fuses: flashRows\n    pins: "{pins}"\n    xosc: {xosc}\n    PM -> nvic@0\n    IRQ -> nvic@1',
           "nvm: Miscellaneous.SimoraSamNvm @ sysbus 0x41004000\n    sys: sys\n    flash: flash\n    fuses: flashRows\n    IRQ -> nvic@5",
           "wdt: Miscellaneous.SimoraSamWdt @ sysbus 0x40001000\n    sys: sys\n    IRQ -> nvic@2",
           "rtc: Miscellaneous.SimoraSamRtc @ sysbus 0x40001400\n    sys: sys\n    IRQ -> nvic@3",
           "eic: Miscellaneous.SimoraSamEic @ sysbus 0x40001800\n    sys: sys\n    nvic: nvic\n    IRQ -> nvic@4",
           f"dsu: Miscellaneous.SimoraSamDsu @ sysbus 0x41002000\n    did: {chip['did']:#x}"]
    for n, port in enumerate("AB"):   # and the single-cycle I/O bus (IOBUS) of the M0+
        at = 0x41004400 + 0x80 * n
        out.append(f"gpioPort{port}: Miscellaneous.SimoraSamPort @ {{ sysbus {at:#x}; sysbus {0x60000000 + 0x80 * n:#x} }}\n    sys: sys\n    port: {n}")
    for n in range(6):
        out.append(f"sercom{n}: Miscellaneous.SimoraSamSercom @ sysbus {0x42000800 + 0x400 * n:#x}\n    sys: sys\n    number: {n}\n    IRQ -> nvic@{9 + n}")
    out += ["evsys: Miscellaneous.SimoraSamEvsys @ sysbus 0x42000400\n    sys: sys\n    IRQ -> nvic@8",
            "dmac: Miscellaneous.SimoraSamDmac @ sysbus 0x41004800\n    sys: sys\n    IRQ -> nvic@6"]
    for unit, at, irq in [(f"tcc{n}", 0x42002000 + 0x400 * n, 15 + n) for n in range(3)] + [(f"tc{n}", 0x42002C00 + 0x400 * (n - 3), 15 + n) for n in range(3, 8)]:
        out.append(f"{unit}: Miscellaneous.SimoraSam{'Tcc' if 'tcc' in unit else 'Tc'} @ sysbus {at:#x}\n    sys: sys\n    number: {unit[-1]}\n    IRQ -> nvic@{irq}")
    out += ["adc1: Miscellaneous.SimoraSamAdc @ sysbus 0x42004000\n    sys: sys\n    IRQ -> nvic@23",
            "dac: Miscellaneous.SimoraSamDac @ sysbus 0x42004800\n    sys: sys\n    IRQ -> nvic@25"]
    out += [f"{unit}: Miscellaneous.SimoraSamMissing @ sysbus {at:#x}\n    sys: sys\n    bit: {bit}" for unit, (at, bit) in NOT_YET.items()]
    for i, block in enumerate(out):   # what this package has not
        unit = re.match(r"(\w+): \S+ @ sysbus (0x\w+)", block)
        if unit and lacks(chip, unit[1]):
            out[i] = f'{unit[1]}: Miscellaneous.SimoraSamMissing @ sysbus {unit[2]}\n    sys: sys\n    what: "{unit[1]} (not on the {chip["name"]})"'
    return "\n\n".join(out) + "\n"


if __name__ == "__main__":
    print(generate(sys.argv[1]))
