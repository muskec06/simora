# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Renode platforms for Nuvoton's NuMicro M031/M032 (Cortex-M0): `platform: "numicro:M032SE3AE"` in a scenario.

The units are Simora's own (engines/Numicro.cs). simora/chipdata/numicro/M031.json holds which pin can carry which signal, taken from the
register header of Nuvoton's M031BSP (Apache-2.0): python -m simora.numicro --import <folder of the package>
Print a platform: python -m simora.numicro M032SE3AE
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "chipdata" / "numicro"
# Nuvoton's part numbers: M03<1|2> <package> <flash> <SRAM> A E, sizes in KB
FLASH = {"B": 16, "C": 32, "D": 64, "E": 128, "G": 256, "I": 512}
SRAM = {"0": 2, "1": 4, "2": 8, "3": 16, "6": 32, "8": 64, "A": 96}
PART = re.compile(r"^M03([12])([A-Z])([BCDEGI])([012368A])A[EN]$")
# Nuvoton's boards for the two series, by their name without "NuMaker": the chip on them
BOARDS = {"M031SE": "M031SE3AE", "M032SE": "M032SE3AE", "M031KI": "M031KIAAE", "M032KI": "M032KIAAE"}
DMIPS_PER_MHZ = 0.9
MIPS = DMIPS_PER_MHZ * 48   # Arm: 0.9 DMIPS/MHz of the Cortex-M0
HXT = 32_000_000   # the crystal that the package's system_M031Series.h assumes
NOT_YET = {"ebi": (0x40010000, 0x1000),
           "wwdt": (0x40040100, 0x100),
           "usbd": (0x400C0000, 0x1000)}
UART_IRQ = {0: 12, 2: 12, 1: 13, 3: 13, 4: 27, 6: 27, 5: 17, 7: 17}


def hand_bus(part: dict) -> str:
    """The bus of a part as one name; buses that the firmware drives by hand have one per set of pins."""
    if part.get("bus") not in ("i2c", "spi"):
        return str(part.get("bus"))
    return "-".join([part["bus"], *(str((part.get("pins") or {}).get(k, "")) for k in (("sda", "scl") if part["bus"] == "i2c" else ("sck", "mosi", "miso")))])


def on_i2c(part: dict) -> bool:
    """Whether a part of a board sits on an I2C bus (the i.MX RT calls it lpi2c). A USCI or a SERCOM is one for a part with an address, and an SPI bus for one with a chip select."""
    bus = str(part.get("bus", ""))
    return bus.startswith(("i2c", "lpi2c")) or bus.startswith(("usci", "sercom")) and "address" in part


def is_numicro(platform: str) -> bool:
    return str(platform).startswith("numicro:")


def part(name: str) -> dict | None:
    """Memory and clock limits by the part number (M032SE3AE); None for a name that is not an M031 or M032."""
    m = PART.match(re.sub(r"[^A-Z0-9]", "", name.upper()))
    if not m:
        return None
    flash = FLASH[m.group(3)]
    has = parts().get(re.sub(r"N$", "E", m.group(0)))   # None: a part number that the manual does not list; it gets every unit
    # flash of 256 KB and more: pages of 2 KB (manual 6.4.4.1); PDID: only the digit that Nuvoton's M031Series.h names (CHIP_SERIES_NUM_x)
    more = {"page": 2048 if flash >= 256 else 512, "ldrom": 1024 * (has["units"]["ldrom"] if has else 4), "sprom": has["units"]["sprom"] if has else 512,
            "pdid": ({"G": 6, "I": 1}.get(m.group(3)) or int(m.group(3), 16)) << 8}
    return {**more, "name": m.group(0), "flash": flash * 1024, "ram": SRAM[m.group(4)] * 1024, "pll": bool(has["units"]["pll"]) if has else flash >= 64,
            "max_hz": 72_000_000 if flash >= 256 else 48_000_000, "units": has and has["units"], "pins": has and set(has["pins"].split())}


def parts() -> dict:
    """{part number: {"units": {name: how many}, "pins": "PA0 PA1 ..."}} by Nuvoton's manual"""
    return json.loads((DATA / "parts.json").read_text())["parts"]


def lacks(chip: dict, unit: str) -> bool:
    """Whether this part has no such unit (uart3, pwm1, qspi0, rtc), though others of the series do."""
    name, n = re.fullmatch(r"(.*?)(\d*)", unit).groups()
    count = (chip["units"] or {}).get({"usbd": "usb"}.get(name, name))
    if name == "usci":   # the manual counts one on the M032xC and names its pins USCI1
        return count == 0
    return count is not None and int(n or 0) >= (count // 6 if name in ("pwm", "bpwm") else count)   # PWM: channels, six in a unit


def chip_of(name: str) -> str:
    """The part number for a name as a user writes it (m032se3ae, NuMaker-M032SE); "" when it is not an M031 or M032 that this file knows."""
    name = re.sub(r"[^A-Z0-9]", "", name.upper()).removeprefix("NUMAKER")
    return BOARDS.get(name) or (name if part(name) else "")


def signals() -> dict:
    """{signal: {pin: its number in GPx_MFP}}"""
    return json.loads((DATA / "M031.json").read_text())["signals"]


def generate(name: str, hxt: int = HXT) -> str:
    chip = part(name)
    if not chip:
        raise ValueError(f"{name} is not a part number of the M031/M032 series (for example M032SE3AE)")
    there = {s: {p: n for p, n in where.items() if chip["pins"] is None or p in chip["pins"]} for s, where in signals().items()
             if not ((unit := re.match(r"(?:UART|B?PWM|QSPI|USCI|ACMP)\d", s)) and lacks(chip, unit[0].lower()))}
    pins = ";".join(f"{s}=" + ",".join(f"{p[1:]}:{n}" for p, n in where.items()) for s, where in there.items() if where)
    hxt = 0 if lacks(chip, "hxt") else hxt
    out = [f"// Nuvoton {chip['name']}, made by simora/numicro.py",
           f"flash: Memory.MappedMemory @ sysbus 0x0\n    size: {chip['flash']:#x}", f"sram: Memory.MappedMemory @ sysbus 0x20000000\n    size: {chip['ram']:#x}",
           "nvic: IRQControllers.NVIC @ sysbus 0xE000E000\n    systickFrequency: 48000000\n    priorityMask: 0xC0\n    IRQ -> cpu@0",
           'cpu: CPU.CortexM @ sysbus\n    cpuType: "cortex-m0"\n    nvic: nvic',
           f'sys: Miscellaneous.SimoraNumicroSys @ sysbus 0x40000000\n    nvic: nvic\n    pins: "{pins}"\n    hxt: {hxt}\n    pll: {str(chip["pll"]).lower()}\n    maxHz: {chip["max_hz"]}\n    hasLxt: {str(not lacks(chip, "lxt")).lower()}\n    pdid: {chip["pdid"]:#x}']
    for memory, at in (("Ldrom", 0x100000), ("Sprom", 0x200000), ("Config", 0x300000)):
        out.append(f"flash{memory}: Memory.MappedMemory @ sysbus {at:#x}\n    size: 0x2000")
    out += [f"fmc: Miscellaneous.SimoraNumicroFmc @ sysbus 0x4000C000\n    sys: sys\n    aprom: flash\n    ldrom: flashLdrom\n    sprom: flashSprom\n    config: flashConfig\n"
            f"    apromSize: {chip['flash']:#x}\n    ldromSize: {chip['ldrom']:#x}\n    spromSize: {chip['sprom']:#x}\n    pageSize: {chip['page']:#x}",
            "crc: Miscellaneous.SimoraNumicroCrc @ sysbus 0x40031000\n    sys: sys", "hdiv: Miscellaneous.SimoraNumicroHdiv @ sysbus 0x40014000\n    sys: sys"]
    irqs = defaultdict(list)   # NVIC line: [(unit, its output)]
    for n, port in enumerate("ABCDEFGH"):
        irqs[4 if port in "ABGH" else 5].append((f"gpioPort{port}", "IRQ"))
        irqs[2].append((f"gpioPort{port}", "EINT024"))
        irqs[3].append((f"gpioPort{port}", "EINT135"))
        out.append(f"gpioPort{port}: Miscellaneous.SimoraNumicroGpio @ sysbus {0x40004000 + 0x40 * n:#x}\n    sys: sys\n    port: {n}")
    out.append("gpioPins: Miscellaneous.SimoraNumicroPins @ sysbus 0x40004440\n" + "\n".join(f"    {p.lower()}: gpioPort{p}" for p in "ABCDEFGH"))
    for n in range(8):
        irqs[UART_IRQ[n]].append((f"uart{n}", "IRQ"))
        out.append(f"uart{n}: Miscellaneous.SimoraNumicroUart @ sysbus {0x40070000 + 0x1000 * n:#x}\n    sys: sys\n    number: {n}")
    for n, at in enumerate((0x40050000, 0x40050020, 0x40051000, 0x40051020)):
        irqs[8 + n].append((f"timer{n}", "IRQ"))
        out.append(f"timer{n}: Miscellaneous.SimoraNumicroTimer @ sysbus {at:#x}\n    sys: sys\n    number: {n}")
    for n, at in enumerate((0x40080000, 0x40081000)):
        irqs[18 + n].append((f"i2c{n}", "IRQ"))
        out.append(f"i2c{n}: Miscellaneous.SimoraNumicroI2c @ sysbus {at:#x}\n    sys: sys\n    number: {n}")
    for name, at, irq, quad in (("spi0", 0x40061000, 14, "false"), ("qspi0", 0x40060000, 15, "true")):
        irqs[irq].append((name, "IRQ"))
        out.append(f"{name}: Miscellaneous.SimoraNumicroSpi @ sysbus {at:#x}\n    sys: sys\n    quad: {quad}")
    for n, at in enumerate((0x400D0000, 0x400D1000)):
        irqs[22].append((f"usci{n}", "IRQ"))
        out.append(f"usci{n}: Miscellaneous.SimoraNumicroUsci @ sysbus {at:#x}\n    sys: sys\n    number: {n}")
    irqs[29].append(("adc1", "IRQ"))
    out.append("adc1: Miscellaneous.SimoraNumicroAdc @ sysbus 0x40043000\n    sys: sys")
    irqs[25].append(("acmp", "IRQ"))
    out.append("acmp: Miscellaneous.SimoraNumicroAcmp @ sysbus 0x40045000\n    sys: sys\n    adc: adc1")
    for name, at, irq in (("pwm0", 0x40058000, 6), ("pwm1", 0x40059000, 7), ("bpwm0", 0x4005A000, 20), ("bpwm1", 0x4005B000, 21)):
        irqs[irq].append((name, "IRQ"))
        out.append(f"{name}: Miscellaneous.SimoraNumicroPwm @ sysbus {at:#x}\n    sys: sys\n    number: {name[-1]}\n    basic: {str(name[0] == 'b').lower()}")
    channels = 9 if chip["units"] is None else chip["units"].get("pdma", 0)
    irqs[26].append(("pdma", "IRQ"))
    out.append(f"pdma: Miscellaneous.SimoraNumicroPdma @ sysbus 0x40008000\n    sys: sys\n    channels: {channels}")
    irqs[1].append(("wdt", "IRQ"))
    irqs[28].append(("sys", "IRQ"))
    irqs[0].append(("sys", "BOD"))
    irqs[31].append(("rtc", "IRQ"))
    out.append("rtc: Miscellaneous.SimoraNumicroRtc @ sysbus 0x40041000\n    sys: sys")
    out.append("wdt: Miscellaneous.SimoraNumicroWdt @ sysbus 0x40040000\n    sys: sys")
    out += [f"{unit}: Miscellaneous.SimoraNumicroMissing @ sysbus {at[0]:#x}\n    size: {at[1]:#x}" for unit, at in NOT_YET.items()]
    for i, block in enumerate(out):   # what only the bigger parts have
        unit = re.match(r"(\w+): Miscellaneous\.SimoraNumicro(?:Uart|Usci|Timer|I2c|Spi|Pwm|Pdma|Rtc|Acmp|Missing) @ sysbus (0x\w+)", block)
        if unit and lacks(chip, unit[1]):
            size = NOT_YET.get(unit[1], (0, 0x20 if "timer" in unit[1] else 0x1000))[1]
            out[i] = f'{unit[1]}: Miscellaneous.SimoraNumicroMissing @ sysbus {unit[2]}\n    size: {size:#x}\n    part: "{chip["name"]}"'
            for line in irqs:
                irqs[line] = [x for x in irqs[line] if x[0] != unit[1]]
    links = defaultdict(list)
    for line, sources in sorted((n, x) for n, x in irqs.items() if x):
        if len(sources) == 1:
            links[sources[0][0]].append(f"    {sources[0][1]} -> nvic@{line}")
            continue
        out.append(f"nvicInput{line}: Miscellaneous.CombinedInput @ none\n    numberOfInputs: {len(sources)}\n    -> nvic@{line}")
        for i, (unit, output) in enumerate(sources):
            links[unit].append(f"    {output} -> nvicInput{line}@{i}")
    return "\n\n".join(block + "".join("\n" + line for line in links.get(block.split(":")[0], ())) for block in out) + "\n"


def import_signals(bsp: Path) -> dict:
    """The pin functions from the package's sys.h: SYS_GPB_MFPH_PB13MFP_UART0_TXD (0x06UL<<...)"""
    text = (bsp / "Library/StdDriver/inc/sys.h").read_text(errors="replace")
    found = defaultdict(dict)
    for port, pin, signal, value in re.findall(r"SYS_GP[A-H]_MFP[LH]_P([A-H])(\d+)MFP_(\w+?)\s+\(0x([0-9A-Fa-f]+)UL", text):
        if signal != "GPIO" and not signal.startswith("EBI_"):
            found[re.sub(r"^ADC0_", "ADC_", signal)][f"P{port}{pin}"] = int(value, 16)
    return {s: found[s] for s in sorted(found)}


def import_parts(manual: str) -> dict:
    """The units and pins of every part out of the Technical Reference Manual (Rev 2.02, `pdftotext -layout`): chapter 3.2 and the tables 4.1-n."""
    lines = manual.splitlines()
    rows = {"pll": r"PLL \(MHz\)", "timer": "32-bit Timer", "usci": "USCI", "uart": "UART", "qspi": "QSPI", "pwm": "PWM", "bpwm": "BPWM", "pdma": "PDMA", "ebi": "EBI",
            "ldrom": r"LDROM \(KB\)", "sprom": r"SPROM \(Bytes\)", "hxt": "HXT", "lxt": "LXT", "rtc": "RTC", "acmp": "Analog Comparator", "io": "I/O"}
    found, names = {}, []
    for line in lines:
        words = line.split()
        if re.match(r"3\.2\.\d+ +M03[12] ", line.strip()):
            series, names = re.search(r"M03[12]", line).group(0), []
        elif not names and words and all(re.fullmatch(r"[FETLSK][B-EGI][0-9A]AE", w) for w in words):
            names = [series + w for w in words]
            found.update({n: {"units": {"i2c": 2, "spi": 1, "usb": int(series == "M032")}} for n in names})
        for unit, title in rows.items() if names else ():
            m = re.match(rf"\s*{title}((?:\s+(?:\d+|-|√))+)\s*$", line)
            if m and unit not in found[names[0]]["units"]:
                each = [int(v) if v.isdigit() else int(v == "√") for v in m[1].split()]
                for n, v in zip(names, each if len(each) > 1 else each * len(names), strict=True):
                    found[n]["units"][unit] = v
    begin = max(i for i, line in enumerate(lines) if re.match(r"\s*3\.3 +M031/M032 Series Feature Comparison", line))   # the pins' chapter follows
    for i, line in enumerate(lines):
        m = re.search(r"Table 4\.1-\d+ (M03[12]\w+) Multi-function Pin Table(?! *\.)", line)
        if m:
            text = "\n".join(lines[begin:i])
            pins = {f"P{a}{b}" for a, b in re.findall(r"(?m)^\s*(?:\d+)?\s*P([A-H])\.(\d+)\s*(?:/|$)", text[text.find("Pin Function"):])}
            name = {"M032SE2AE": "M032SE3AE"}.get(m[1], m[1])   # a slip in that table's title
            if len(pins) != found[name]["units"].pop("io"):     # the two chapters have to agree
                raise ValueError(f"{name}: {len(pins)} pins, not what chapter 3.2 says")
            found[name]["pins"] = " ".join(sorted(pins, key=lambda p: (p[1], int(p[2:]))))
            begin = i + 1
    return found


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--import"]:
        DATA.mkdir(parents=True, exist_ok=True)
        rows = ",\n".join(f'  "{s}": {json.dumps(w)}' for s, w in import_signals(Path(argv[1])).items())
        (DATA / "M031.json").write_text('{"source": "Nuvoton M031BSP, Library/StdDriver/inc/sys.h (Apache-2.0)", "signals": {\n' + rows + "\n}}\n")
        return
    if argv[:1] == ["--import-parts"]:
        rows = ",\n".join(f'  "{n}": {json.dumps(p)}' for n, p in import_parts(Path(argv[1]).read_text(errors="replace")).items())
        (DATA / "parts.json").write_text('{"source": "Nuvoton M031/M032 Technical Reference Manual Rev 2.02, chapters 3.2 and 4.1", "parts": {\n' + rows + "\n}}\n")
        return
    print(generate(argv[0]))


if __name__ == "__main__":
    main()
