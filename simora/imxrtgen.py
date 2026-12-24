# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What an i.MX RT1064 bus needs before it reaches a pin (ChipSetup.cs): pad multiplexer, input select, clock gate.

The pads come from NXP's pin data in zephyrproject-rtos/hal_nxp (Apache-2.0), kept in compact form in
simora/chipdata/nxp/MIMXRT1064.json: signal -> [[pad, mux register, mode, select register, select value], ...].

Import:   python -m simora.imxrtgen mimxrt1064dvl6a-pinctrl.dtsi   (downloaded; revision in chipdata/nxp/UPSTREAM.md)
"""
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "chipdata" / "nxp" / "MIMXRT1064.json"
# Labels as on the STM32 (runexpect._hint), and whether the signal comes in through the input select register.
SIGNALS = {"lpi2c": {"SCL": ("scl", True), "SDA": ("sda", True)},
           "lpspi": {"SCK": ("sck", False), "MOSI": ("sdo", False), "MISO": ("sdi", True)}}
CCM = 0x400FC000
# Clock gate of unit 1: CCGR register offset and bit; the units follow each other, 2 bits each (RT1064 manual, CCM_CCGR1
# CG0..3 = LPSPI1..4 and CCM_CCGR2 CG3..5 = LPI2C1..3; LPI2C4 is CCM_CCGR6 CG12).
GATES = {"lpspi": (0x6C, 0), "lpi2c": (0x70, 6)}
GATE_LPI2C4 = (0x80, 24)


def import_pads(src: Path) -> dict:
    out: dict = {}
    for pad, signal, mux, mode, sel, value in re.findall(
            r"iomuxc_(gpio_\w+?_\d\d)_(lpi2c\d_(?:scl|sda)|lpspi\d_(?:sck|sdo|sdi)): \S+ \{\s*"
            r"pinmux = <(0x[0-9a-f]+) (\d+) (0x[0-9a-f]+) (\d+) 0x[0-9a-f]+>", src.read_text()):
        out.setdefault(signal, []).append([pad.upper(), int(mux, 16), int(mode), int(sel, 16), int(value)])
    return dict(sorted(out.items()))


PORTS = {"AD_B0": (1, 0), "AD_B1": (1, 16), "B0": (2, 0), "B1": (2, 16), "EMC": (4, 0), "SD_B0": (3, 12), "SD_B1": (3, 0)}   # ALT5, manual 10.1.1


def pads(signal: str) -> list:
    """[mux register, its value for the signal, GPIO port, pin] for each pad that carries it (lpi2c1_sda)."""
    out = []
    for pad, mux, mode, *_ in json.loads(DATA.read_text()).get(signal, []):
        group, n = pad.removeprefix("GPIO_").rsplit("_", 1)
        port, first = PORTS[group]
        out.append((mux, mode, port, first + int(n)))
    return out


def bus_needs(bus: str) -> str:
    """The needs of `bus` (lpi2c1, lpspi1) in the format of ChipSetup.cs; "" for any other bus."""
    kind, unit = bus[:5], int(bus[5:] or 0) if bus[5:].isdigit() else 0
    pads = json.loads(DATA.read_text())
    if kind not in SIGNALS or f"{bus}_{next(iter(SIGNALS[kind].values()))[0]}" not in pads:
        return ""
    out = []
    for label, (signal, is_input) in SIGNALS[kind].items():
        alts = [f"{mux:x},f,{mode:x}" + (f"&{sel:x},7,{value:x}" if is_input and sel else "")
                for _, mux, mode, sel, value in pads[f"{bus}_{signal}"]]
        out.append(f"{label}:{'|'.join(alts)}")
    offset, bit = GATES[kind]
    offset, bit = GATE_LPI2C4 if bus == "lpi2c4" else (offset, bit + 2 * (unit - 1))
    out.append(f"clock:{CCM + offset:x},{3 << bit:x},{3 << bit:x}")
    return ";".join(out)


if __name__ == "__main__":
    data = import_pads(Path(sys.argv[1]))
    DATA.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in data.items()) + "\n}\n")
    print(f"{DATA}: {len(data)} signals")
