# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Renode platform descriptions for STM32 chips, generated from stm32-data (S2-22).

Renode's models follow an IP block version, not a chip, so a chip's platform can be put together from its
peripheral list: base addresses, register block versions, interrupt numbers and timer pins come from
embassy-rs/stm32-data-generated (Apache-2.0 or MIT, derived from ST's CubeMX database), kept in compact form in
simora/chipdata/stm32/<CHIP>.json. Each supported family (C0, F1, F4, G0, G4, L4) has a short rule set below: which Renode or Simora
model serves each block, the clock (RCC) model, reset values, and the pieces a family needs for the HAL to get
through its start-up (FLASH_ACR read back, bit-band aliases on Cortex-M3/M4). Everything is wired in the
peripheral's own block, interrupts shared by several sources through a CombinedInput, so no later block replaces
a connection made earlier (docs/lessons.md).

Use in a scenario:   board: {platform: "stm32:STM32F103C8", ...}
Print one:           python -m simora.stm32gen STM32F103C8
Import chip files:   python -m simora.stm32gen --import --registers DIR STM32F103C8.json ...   (downloaded stm32-data chip files;
                     DIR holds registers/rcc_<version>.json of its RCC, and afio_f1.json for an F1)
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "chipdata" / "stm32"
FAMILIES = {"STM32C0": "c0", "STM32F1": "f1", "STM32F4": "f4", "STM32G0": "g0", "STM32G4": "g4", "STM32L4": "l4"}
CPU = {"cm0": "cortex-m0", "cm0p": "cortex-m0", "cm3": "cortex-m3", "cm4": "cortex-m4", "cm7": "cortex-m7"}
# Renode's hand-written platform files and the family each one serves (the older path, renode.platform_copy).
HAND_FILES = {"stm32f4.repl": "f4", "stm32g0.repl": "g0", "stm32f103.repl": "f1", "stm32f767.repl": "f7", "stm32h743.repl": "h7"}
# Hand-written files whose chip setup is checked too: only the signals and enable bits come from the chip data.
HAND_CHIPS = {"stm32f767.repl": "STM32F767ZI", "stm32h743.repl": "STM32H743ZI"}
# System memory (UID, flash size, calibration values) read back as zeros instead of bus errors, below the option
# bytes: F4 0x1FFF0000-0x1FFFC000 (option bytes at 0x1FFFC000 belong to the flash controller), F1 up to
# 0x1FFFF800, G0 up to 0x1FFF7800.
SYSMEM = {"c0": (0x1FFF0000, 0x7800), "f4": (0x1FFF0000, 0xC000), "f1": (0x1FFFF000, 0x800), "g0": (0x1FFF0000, 0x7800),
          "l4": (0x1FFF0000, 0x7800), "g4": (0x1FFF0000, 0x7800)}
# GPIO reset values the HAL relies on (SWD pins in their alternate function; G0 pins reset to analog mode).
GPIO_RESET = {
    "f4": {"A": (0xA8000000, 0x0C000000, 0x64000000), "B": (0x00000280, 0x000000C0, 0x00000100)},
    "g0": {"A": (0xEBFFFFFF, 0x0C000000, 0x24000000), "*": (0xFFFFFFFF, 0, 0)},
    "c0": {"A": (0xEBFFFFFF, 0x0C000000, 0x24000000), "*": (0xFFFFFFFF, 0, 0)},
    "l4": {"A": (0xABFFFFFF, 0x0C000000, 0x64000000), "B": (0xFFFFFEBF, 0, 0x00000100), "*": (0xFFFFFFFF, 0, 0)},
    "g4": {"A": (0xABFFFFFF, 0x0C000000, 0x64000000), "B": (0xFFFFFEBF, 0, 0x00000100), "*": (0xFFFFFFFF, 0, 0)},
}
# EXTI lines beyond the 16 GPIO lines, by the interrupt they reach (when the chip has it).
EXTI_EXTRA = {"f4": {16: "PVD", 17: "RTC_Alarm", 18: "OTG_FS_WKUP", 22: "RTC_WKUP"},
              "f1": {16: "PVD", 17: "RTC_Alarm", 18: "USBWakeUp"},
              "l4": {16: "PVD_PVM", 18: "RTC_Alarm", 20: "RTC_WKUP"},
              "g4": {16: "PVD_PVM", 17: "RTC_Alarm", 20: "RTC_WKUP"}}
TIMER_OUT = {"BRK": "BreakInterrupt", "UP": "UpdateInterrupt", "TRG": "TriggerInterrupt",
             "COM": "CommutationInterrupt", "CC": "CaptureCompareInterrupt"}
CAN_OUT = {"TX": 0, "RX0": 1, "RX1": 2, "SCE": 3}   # Renode STMCAN outputs


def chips() -> list:
    """The chips a platform can be generated for."""
    return sorted(p.stem for p in DATA.glob("STM32*.json") if p.stem not in HAND_CHIPS.values())


def load(chip: str) -> dict:
    path = DATA / f"{chip.upper()}.json"
    if not path.exists():
        near = [c for c in chips() if c.startswith(chip.upper()[:9])] or chips()
        raise ValueError(f"no stm32-data for {chip} (have: {', '.join(near)}; add one with "
                         f"python -m simora.stm32gen --import)")
    return json.loads(path.read_text())


def family_of(platform: str):
    """The Simora family key ("f4", "g0", "f1") of a board's platform, or None."""
    platform = str(platform)
    if platform.startswith("stm32:"):
        try:
            return FAMILIES.get(load(platform[6:])["family"])
        except ValueError:
            return None
    return HAND_FILES.get(Path(platform.removeprefix("simora:")).name)


DMIPS_PER_MHZ = {"g0": 0.95, "c0": 0.95, "f1": 1.25, "l4": 1.25, "f4": 1.25, "g4": 1.25, "f7": 2.14, "h7": 2.14, "nrf52": 1.25}   # Arm: M0+ 0.95, M3 and M4 1.25, M7 2.14
TOP_MHZ = {"g0": 64, "c0": 48, "f1": 72, "l4": 80, "f4": 100, "g4": 170, "f7": 216, "h7": 480, "nrf52": 64}
CORE_DMIPS = {f: DMIPS_PER_MHZ[f] * mhz for f, mhz in TOP_MHZ.items()}   # of the family's fastest member
RENODE_MIPS = 100   # what Renode gives every CPU: more would cost host time in each busy loop


def cpu_mips(family: str | None) -> int:
    """Instructions per virtual microsecond: the chip's own speed, but at most Renode's 100. No board computes faster here than on the bench."""
    return int(min(RENODE_MIPS, CORE_DMIPS.get(family, RENODE_MIPS)))


class Wiring:
    """Blocks of a .repl with their connections; NVIC inputs with several sources get a CombinedInput."""

    def __init__(self):
        self.blocks = {}                 # name -> header and property lines
        self.links = defaultdict(list)   # (block, output) -> targets; output "" is the default one
        self.irqs = defaultdict(list)    # NVIC line -> [(block, output)]

    def add(self, name, header, *props):
        self.blocks[name] = [header, *[f"    {p}" for p in props]]

    def link(self, block, output, target):
        if target not in self.links[(block, str(output))]:
            self.links[(block, str(output))].append(target)

    def irq(self, block, output, number):
        if number is not None and (block, str(output)) not in self.irqs[number]:
            self.irqs[number].append((block, str(output)))

    def text(self) -> str:
        for n, srcs in sorted(self.irqs.items()):
            if len(srcs) == 1:
                self.link(*srcs[0], f"nvic@{n}")
                continue
            self.add(f"nvicInput{n}", "Miscellaneous.CombinedInput @ none", f"numberOfInputs: {len(srcs)}")
            self.link(f"nvicInput{n}", "", f"nvic@{n}")
            for i, src in enumerate(srcs):
                self.link(*src, f"nvicInput{n}@{i}")
        out = []
        for name, lines in self.blocks.items():
            out.append(f"{name}: {lines[0]}")
            out += lines[1:]
            for (block, output), targets in self.links.items():
                if block == name:
                    out.append(f"    {output + ' ' if output else ''}-> {' | '.join(targets)}")
            out.append("")
        return "\n".join(out)


def generate(chip: str, timer_hz=None, systick_hz=None, timer_hz_apb2=None) -> str:
    """The platform description of a chip, with Simora's models put in."""
    d = load(chip)
    fam = FAMILIES.get(d["family"])
    if fam is None:
        raise ValueError(f"{d['name']}: family {d['family']} has no Simora rules yet "
                         f"(supported: {', '.join(sorted(FAMILIES))})")
    irqn = d["interrupts"]
    periph = {p["name"]: p for p in d["peripherals"]}
    w = Wiring()
    skipped = []

    def irq_of(p, signal):
        name = p.get("irqs", {}).get(signal)
        return irqn.get(name) if name else None

    # Memory: flash (banks, without OTP), RAM in contiguous runs, system memory.
    flash = [m for m in d["memory"] if m["kind"] == "flash" and 0x08000000 <= m["address"] < 0x09000000]
    w.add("flash", "Memory.MappedMemory @ sysbus 0x08000000",
          f"size: {max(m['address'] + m['size'] for m in flash) - 0x08000000:#x}")
    runs = []
    for m in sorted((m for m in d["memory"] if m["kind"] == "ram"), key=lambda m: m["address"]):
        if runs and runs[-1][0] + runs[-1][1] == m["address"]:
            runs[-1][1] += m["size"]
        else:
            runs.append([m["address"], m["size"]])
    for i, (addr, size) in enumerate(runs):
        w.add("sram" if addr == 0x20000000 else f"ram{i}", f"Memory.MappedMemory @ sysbus {addr:#x}", f"size: {size:#x}")
    w.add("sysmem", f"Memory.MappedMemory @ sysbus {SYSMEM[fam][0]:#x}", f"size: {SYSMEM[fam][1]:#x}")
    if fam == "f4":
        w.add("flash_controller", "MTD.STM32F4_FlashController @ {\n        sysbus "
              f"{periph['FLASH']['address']:#x};\n        sysbus new Bus.BusMultiRegistration "
              '{ address: 0x1FFFC000; size: 0x100; region: "optionBytes" }\n    }', "flash: flash")
    else:   # C0, F1, G0, G4, L4: Stm32Flash.cs (ACR reads back the wait states, pages erase for vr::Settings)
        banks = sorted(m["address"] for m in flash)
        w.add("flash_controller", f"Miscellaneous.SimoraStm32Flash @ sysbus {periph['FLASH']['address']:#x}",
              f'layout: "{"f1" if fam == "f1" else "new"}"', f"pageSize: {0x400 if fam == 'f1' else 0x800:#x}",
              *([f"bank2Base: {banks[1]:#x}"] if fam in ("l4", "g4") and len(banks) > 1 else []),
              *(["pnbBits: 8"] if fam == "l4" else ["pnbBits: 7"] if fam == "g4" else ["pnbBits: 6"] if fam == "c0" else []))

    # Core.
    w.add("nvic", "IRQControllers.NVIC @ sysbus 0xE000E000",
          f"priorityMask: {(0xFF << (8 - d['nvic_priority_bits'])) & 0xFF:#x}",
          f"systickFrequency: {int(systick_hz or 72000000)}")
    w.link("nvic", "IRQ", "cpu@0")
    w.add("cpu", "CPU.CortexM @ sysbus", f'cpuType: "{CPU[d["core"]]}"', "nvic: nvic")
    if fam in ("f1", "f4", "l4", "g4"):   # the HAL sets RCC and other bits through the bit-band aliases
        w.add("bitbandPeripherals", "Miscellaneous.BitBanding @ sysbus <0x42000000, +0x2000000>", "peripheralBase: 0x40000000")
        w.add("bitbandSram", "Miscellaneous.BitBanding @ sysbus <0x22000000, +0x200000>", "peripheralBase: 0x20000000")

    # Clocks, power, watchdog.
    rcc = periph["RCC"]["address"]
    if fam == "f4":
        w.add("rcc", f"Miscellaneous.STM32F4_RCC @ sysbus {rcc:#x}", "rtcPeripheral: rtc")
        w.add("pwr", f"Miscellaneous.SimoraStm32F4Pwr @ sysbus {periph['PWR']['address']:#x}")
    elif fam in ("g0", "c0"):   # C0: the same map without the PLL, CSR1 and CSR2 in the places of BDCR and CSR
        w.add("rcc", f"Miscellaneous.SimoraStm32G0Rcc @ sysbus {rcc:#x}", *(["c0: true"] if fam == "c0" else []))
        w.add("pwr", f"Miscellaneous.SimoraStm32LpPwr @ sysbus {periph['PWR']['address']:#x}", "rtcIsr: -1")
    elif fam == "l4":   # Stm32LpPwr.cs: VOS/VOSF as the HAL expects, STANDBY with its wake-up sources
        w.add("rcc", f"Miscellaneous.SimoraStm32L4Rcc @ sysbus {rcc:#x}")
        w.add("pwr", f"Miscellaneous.SimoraStm32LpPwr @ sysbus {periph['PWR']['address']:#x}")
    elif fam == "g4":   # the L4 register map with other reset values; PWR as on L4 and G0, RTC v3 keeps its own flags
        w.add("rcc", f"Miscellaneous.SimoraStm32L4Rcc @ sysbus {rcc:#x}", "g4: true")
        w.add("pwr", f"Miscellaneous.SimoraStm32LpPwr @ sysbus {periph['PWR']['address']:#x}", "rtcIsr: -1")
    else:
        w.add("rcc", f"Miscellaneous.SimoraStm32F1Rcc @ sysbus {rcc:#x}")
        w.add("pwr", f"Miscellaneous.SimoraStm32F4Pwr @ sysbus {periph['PWR']['address']:#x}", "rtcIsr: -1")   # same CR/CSR bits
    w.add("iwdg", f"Timers.SimoraStm32Iwdg @ sysbus {periph['IWDG']['address']:#x}",
          f"frequency: {40000 if fam == 'f1' else 32000}", *(["g0: true"] if fam in ("g0", "c0") else []),
          *(["f1: true"] if fam == "f1" else []), *(["l4: true"] if fam in ("l4", "g4") else []))

    # EXTI and the GPIO ports.
    exti = periph["EXTI"]
    ports = sorted(n[4] for n in periph if re.fullmatch(r"GPIO[A-K]", n))
    if fam == "f1":   # Renode's AFIO takes ports A-G; the F1 die places them every 0x400 from 0x40010800
        for i, port in enumerate("ABCDEFG"):
            periph.setdefault(f"GPIO{port}", {"address": 0x40010800 + 0x400 * i})
        ports = list("ABCDEFG")
    if fam in ("g0", "c0"):
        w.add("exti", f"IRQControllers.SimoraStm32G0Exti @ sysbus {exti['address']:#x}")
        for name in ("PVD", "PVD_VDDIO2"):
            if name in irqn:
                w.irq("exti", 16, irqn[name])
    else:
        extra = {line: irqn[name] for line, name in EXTI_EXTRA[fam].items() if name in irqn}
        w.add("exti", f"IRQControllers.STM32F4_EXTI @ sysbus {exti['address']:#x}",
              f"numberOfOutputLines: {max([19 if fam == 'f1' else 24, *[n + 1 for n in extra]])}")
        for line, n in extra.items():
            w.irq("exti", line, n)
    for line in range(16):
        w.irq("exti", line, irq_of(exti, f"EXTI{line}"))
    pin_links = defaultdict(list)   # (port, pin) -> targets of one GPIO input
    for port in ports:
        base = periph[f"GPIO{port}"]["address"]
        if fam == "f1":
            w.add(f"gpioPort{port}", f"GPIOPort.STM32F1GPIOPort @ sysbus <{base:#x}, +0x400>")
            continue
        props = ["numberOfAFs: 16"]
        reset = GPIO_RESET.get(fam, {}).get(port) or GPIO_RESET.get(fam, {}).get("*")
        if reset:
            props = [f"modeResetValue: {reset[0]:#010x}", f"outputSpeedResetValue: {reset[1]:#010x}",
                     f"pullUpPullDownResetValue: {reset[2]:#010x}", *props]
        w.add(f"gpioPort{port}", f"GPIOPort.STM32_GPIOPort @ sysbus <{base:#x}, +0x400>", *props)
        for pin in range(16):   # GPIO -> EXTI: through SYSCFG (F4) or the G0 EXTI's own per-port inputs
            p = ord(port) - ord("A")
            pin_links[(port, pin)].append(f"exti@{64 + 16 * p + pin}" if fam in ("g0", "c0") else f"syscfg#{p}@{pin}")
    if fam in ("f4", "l4", "g4"):   # same EXTICR layout
        w.add("syscfg", f"Miscellaneous.STM32_SYSCFG @ sysbus {periph['SYSCFG']['address']:#x}")
        w.link("syscfg", "[0-15]", "exti@[0-15]")
    if fam == "f1":
        w.add("afio", "GPIOPort.STM32F1AFIO @ sysbus 0xDFFC0000",   # behind SimoraStm32F1Afio, which keeps MAPR
              f"gpioPorts: [{', '.join(f'gpioPort{p}' for p in ports)}]")
        w.link("afio", "[0-15]", "exti@[0-15]")
        w.add("afioRegs", f"Miscellaneous.SimoraStm32F1Afio @ sysbus {periph['AFIO']['address']:#x}", "inner: afio", f"gpioPorts: [{', '.join(f'gpioPort{p}' for p in ports)}]")

    # Serial buses.
    for name, p in sorted(periph.items(), key=lambda kv: kv[1]["address"]):
        kind, ver, low = p.get("kind"), p.get("version") or "", name.lower()
        if kind == "usart" and p.get("block") in ("USART", "LPUART"):
            if ver in ("v1", "v2"):
                w.add(low, f"UART.STM32_UART @ sysbus <{p['address']:#x}, +0x100>")
            else:
                w.add(low, f"UART.STM32F7_USART @ sysbus {p['address']:#x}",
                      f"frequency: {int(systick_hz or 200000000)}", *(["lowPowerMode: true"] if p["block"] == "LPUART" else []))
            w.irq(low, "" if ver in ("v1", "v2") else "IRQ", irq_of(p, "GLOBAL"))
        elif kind == "spi" and name.startswith("SPI"):
            w.add(low, f"SPI.STM32SPI @ sysbus {p['address']:#x}", f"series: STM32Series.{'G0' if fam in ('g0', 'c0', 'l4', 'g4') else 'F4'}")
            w.irq(low, "IRQ", irq_of(p, "GLOBAL"))
        elif kind == "i2c":
            w.add(low, f"I2C.{'SimoraStm32I2c' if ver == 'v1' else 'SimoraStm32I2cV2'} @ sysbus {p['address']:#x}")
            w.irq(low, "EventInterrupt", irq_of(p, "EV"))
            if ver == "v1":
                w.irq(low, "ErrorInterrupt", irq_of(p, "ER"))
        elif kind == "usb":   # Stm32UsbFs.cs and its packet memory, "16x1_512": 16 bits in every word, 512 bytes
            ram = periph["USBRAM"]
            bits, size = ram["version"].split("_")
            stride = 2 if bits == "16x1" else 1
            w.add("usb", f"UART.SimoraStm32UsbFs @ sysbus {p['address']:#x}", f"ram: {ram['address']:#x}", f"stride: {stride}", f"pullUp: {str(fam != 'f1').lower()}")
            w.irq("usb", "IRQ", irq_of(p, "LP"))
            if fam == "g0":
                w.add("usbLine", f"UART.SimoraStm32UsbLine @ sysbus {periph['SYSCFG']['address'] + 0xA0:#x}", "usb: usb")
            w.add("usbRam", f"Memory.MappedMemory @ sysbus {ram['address']:#x}", f"size: {int(size) * stride:#x}")
        elif kind == "can" and ver == "bxcan":
            cname = "can1" if name == "CAN" else low
            w.add(cname, f"CAN.STMCAN @ sysbus <{p['address']:#x}, +0x400>", *(["master: can1"] if cname != "can1" else []))
            for sig, out in CAN_OUT.items():
                w.irq(cname, out, irq_of(p, sig))
        elif kind == "can" and ver.startswith("fdcan") and fam == "g4":   # Stm32Fdcan.cs; can1 to can3, as CanBridge.cs looks for them
            n = int(name[-1])
            w.add(f"can{n}", f"CAN.SimoraStm32Fdcan @ sysbus {p['address']:#x}",
                  f"ram: {periph[f'FDCANRAM{n}']['address']:#x}", f"rcc: {periph['RCC']['address']:#x}")
            for sig in ("IT0", "IT1"):
                w.irq(f"can{n}", sig, irq_of(p, sig))
            if n == 1:
                w.add("fdcanRam", f"Memory.MappedMemory @ sysbus {periph['FDCANRAM1']['address']:#x}", "size: 0xC00")
        elif kind == "dma" and fam == "f4":
            w.add(low, f"DMA.SimoraStm32F4Dma @ sysbus {p['address']:#x}")
            for ch in range(8):
                w.irq(low, ch, irq_of(p, f"CH{ch}"))
        elif kind == "bdma" and fam in ("f1", "g0", "c0", "l4", "g4"):   # channel DMA (Stm32ChannelDma.cs)
            spis = [q["address"] for q in periph.values() if q.get("kind") == "spi" and q["name"].startswith("SPI")]
            usarts = [q for q in periph.values() if q.get("kind") == "usart" and q.get("block") == "USART"]
            old_ip = [q["address"] for q in usarts if (q.get("version") or "") in ("v1", "v2")]
            new_ip = [q["address"] for q in usarts if (q.get("version") or "") not in ("v1", "v2")]
            chans = sorted(int(k[2:]) for k in p.get("irqs", {}) if re.fullmatch(r"CH\d", k)) or [7]
            hexes = lambda xs: " ".join(f"{a:#x}" for a in sorted(xs))
            w.add(low, f"DMA.SimoraStm32ChannelDma @ sysbus {p['address']:#x}", f"channels: {max(chans)}",
                  f'spi: "{hexes(spis)}"', f'usart: "{hexes(old_ip)}"', f'usart3: "{hexes(new_ip)}"',
                  f'adc: "{hexes([q["address"] for n, q in periph.items() if fam == "f1" and n == "ADC1"])}"',
                  f'adc2: "{hexes([q["address"] for n, q in periph.items() if fam in ("l4", "g0", "g4", "c0") and n == "ADC1"])}"')
            for ch in chans:
                w.irq(low, ch - 1, irq_of(p, f"CH{ch}"))
        elif kind == "dmamux":   # routing only: the channel DMA reads requests from the peripherals
            w.add(low, f"Memory.MappedMemory @ sysbus {p['address']:#x}", "size: 0x400")
        elif kind == "adc" and name == "ADC1" and fam == "f4":
            w.add("adc1", f"Analog.SimoraStm32F4Adc @ sysbus {p['address']:#x}", f"TimerHz: {int(timer_hz or 10000000)}")
            w.irq("adc1", "IRQ", irq_of(p, "GLOBAL"))
        elif kind == "adc" and name == "ADC1" and fam in ("f1", "l4", "g0", "g4", "c0"):   # Stm32Adc.cs
            w.add("adc1", f"Analog.SimoraStm32Adc @ sysbus {p['address']:#x}", f'layout: "{fam}"', f"TimerHz: {int(timer_hz or 10000000)}")
            if irq_of(p, "GLOBAL") is not None:
                w.irq("adc1", "IRQ", irq_of(p, "GLOBAL"))
        elif kind == "rtc" and fam in ("f4", "l4"):   # the L4 RTC has the F4 register layout
            w.add("rtc", f"Timers.STM32F4_RTC @ sysbus {p['address']:#x}")
            w.link("rtc", "AlarmIRQ", "exti@17" if fam == "f4" else "exti@18")
            w.link("rtc", "WakeupIRQ", "exti@22" if fam == "f4" else "exti@20")
            w.link("rtc", "WakeupIRQ", "pwr@1")   # STANDBY wake-up (Stm32F4Pwr.cs, Stm32LpPwr.cs)
        elif kind == "rtc" and fam == "f1":   # counter RTC with an alarm: Stm32F1Rtc.cs
            w.add("rtc", f"Timers.SimoraStm32F1Rtc @ sysbus {p['address']:#x}")
            w.irq("rtc", "IRQ", irq_of(p, "ALARM"))
            w.link("rtc", "IRQ", "exti@17")
            w.link("rtc", "IRQ", "pwr@1")
        elif kind == "rtc" and fam in ("g0", "g4", "c0"):   # RTC v3: Stm32G0Rtc.cs; the line also wakes STANDBY (Stm32LpPwr.cs)
            w.add("rtc", f"Timers.SimoraStm32G0Rtc @ sysbus {p['address']:#x}")
            if fam == "g4":   # an edge line of the EXTI, as on the L4 (G0, C0: direct lines)
                w.link("rtc", "IRQ", "exti@20")
            else:
                w.irq("rtc", "IRQ", irq_of(p, "WKUP"))
            w.link("rtc", "IRQ", "pwr@1")
        elif kind == "crc" and fam == "f4":
            w.add("crc", f"CRC.STM32_CRC @ sysbus {p['address']:#x}", "series: STM32Series.F4")
        elif kind == "rng" and fam == "f4":
            w.add("rng", f"Miscellaneous.STM32_RNG @ sysbus {p['address']:#x}", "series: STM32Series.F4")
            w.irq("rng", "", irq_of(p, "GLOBAL"))
        elif kind == "timer":
            continue
        elif kind not in (None, "gpio", "exti", "rcc", "iwdg", "pwr", "flash", "syscfg", "afio", "uid"):
            skipped.append(name)

    # Timers, their channel outputs to the pins (alternate functions) and the pins back to their inputs.
    for name, p in sorted(periph.items(), key=lambda kv: int(kv[0][3:]) if kv[0][3:].isdigit() else 99):
        if p.get("kind") != "timer" or not name[3:].isdigit():
            continue
        num, t = int(name[3:]), f"timer{name[3:]}"
        w.add(t, f"Timers.SimoraStm32Timer @ sysbus {p['address']:#x}", f"frequency: {int((timer_hz_apb2 if p['address'] >= 0x40010000 and timer_hz_apb2 else timer_hz) or 10000000)}",
              f"initialLimit: {0xFFFFFFFF if p.get('block') == 'TIM_GP32' else 0xFFFF:#x}")
        by_sig = {s: irq_of(p, s) for s in TIMER_OUT}
        if len({n for n in by_sig.values() if n is not None}) <= 1:
            w.irq(t, "IRQ", next((n for n in by_sig.values() if n is not None), None))
        else:
            for sig, out in TIMER_OUT.items():
                w.irq(t, out, by_sig[sig])
        for pin, sig, af in p.get("pins", []):
            m = re.fullmatch(r"CH([1-4])", sig)
            pm = re.fullmatch(r"P([A-K])(\d+)", pin)
            if not m or not pm or pm.group(1) not in ports:
                continue
            ch = int(m.group(1)) - 1
            # F1 has no AF numbers: Renode's F1 port takes the timer number in their place.
            w.link(t, ch, f"gpioPort{pm.group(1)}#{int(pm.group(2)):02d}@{num if fam == 'f1' else af}")
            pin_links[(pm.group(1), int(pm.group(2)))].append(f"{t}@{ch}")
    if fam in ("f1", "f4", "l4", "g0", "g4", "c0"):   # PA0 is also the WKUP pin of STANDBY (WKUP1 on L4, G0, G4 and C0)
        pin_links[("A", 0)].append("pwr@0")
    for (port, pin), targets in sorted(pin_links.items()):
        for target in targets:
            w.link(f"gpioPort{port}", pin, target)

    head = (f"// {d['name']} ({d['family']}, {d['core']}): generated by simora.stm32gen from stm32-data; do not edit.\n"
            f"// simora-family: {fam}\n"
            + (f"// Not modelled (reads as unmapped): {', '.join(sorted(skipped))}\n" if skipped else "") + "\n")
    if "adc1" in w.blocks and (dmas := [d for d in ("dma1", "dma2") if d in w.blocks]):   # each triggered conversion goes to the DMA at once
        w.link("adc1", "DmaRequest", " | ".join(f"{d}@100" for d in dmas))
    return head + w.text()


SIGNALS = {"i2c": ("SCL", "SDA"), "spi": ("SCK", "MOSI", "MISO"), "usart": ("TX", "RX")}


def bus_needs(chip: str, bus: str) -> str:
    """What the firmware must have set up before `bus` (i2c1, spi1, usart1) reaches a pin, for ChipSetup.cs: each signal on one of
    its pins (alternate function mode and number; F1: an alternate function output, and the unit's remap value), and
    the unit's clock enable bit. MISO and RX on the F1 are plain inputs: nothing to ask. "" for a bus the data lacks."""
    d = load(chip)
    periph = {p["name"]: p for p in d["peripherals"]}
    p = periph.get(bus.upper())
    if not p or "enable" not in p or p["kind"] not in SIGNALS:
        return ""
    f1 = FAMILIES.get(d["family"]) == "f1"
    out = []
    for sig in SIGNALS[p["kind"]]:
        if f1 and sig in ("MISO", "RX"):
            continue
        alts = []
        for pin, s, af in p["pins"]:
            port = periph.get(f"GPIO{pin[1]}")
            if s != sig or not port:
                continue
            base, n = port["address"], int(pin[2:])
            if f1:   # CRL/CRH, 4 bits a pin: CNF bit 1 = alternate function, MODE != 0 = output
                at, sh = base + 4 * (n // 8), 4 * (n % 8)
                remap = [f"&{periph['AFIO']['address'] + 4:x},{((1 << size) - 1) << bit:x},{v << bit:x}"
                         for bit, size, v, pins in p.get("remap", []) if pin in pins] or [""]
                alts += [f"{at:x},{8 << sh:x},{8 << sh:x}&{at:x},{3 << sh:x},!0{r}" for r in remap]
            else:    # MODER = 2 and the AF number in AFRL/AFRH
                afr = base + 0x20 + 4 * (n // 8)
                alts.append(f"{base:x},{3 << 2 * n:x},{2 << 2 * n:x}&{afr:x},{15 << 4 * (n % 8):x},{af << 4 * (n % 8):x}")
        out.append(f"{sig}:{'|'.join(alts)}")
    offset, bit = p["enable"]
    out.append(f"clock:{periph['RCC']['address'] + offset:x},{1 << bit:x},{1 << bit:x}")
    return ";".join(out)


def spi_mode_bits(chip: str, bus: str) -> tuple | None:
    """(register address, CPOL mask, CPHA mask) of an SPI unit: CR1, on the H7 CFG2."""
    d = load(chip)
    p = next((p for p in d["peripherals"] if p["name"] == bus.upper()), None)
    if p is None:
        return None
    return (p["address"] + 0x0C, 1 << 25, 1 << 24) if d["family"] == "STM32H7" else (p["address"], 2, 1)


# The crystal or clock input of the boards these chips sit on: BlackPill 25 MHz, Nucleo-G474RE 24 MHz (X3), else 8 MHz (the ST-LINK's MCO, Blue Pill).
CRYSTALS = {"STM32F401CC": 25_000_000, "STM32F401CE": 25_000_000, "STM32F411CE": 25_000_000, "STM32G474RE": 24_000_000}


def crystal_hz(chip: str) -> int:
    return CRYSTALS.get(chip.upper(), 8_000_000)


def clock_tree(chip: str, platform: str) -> str:
    """The timers and UARTs of a platform text with their APB, for ClockTree.cs: "timer1:2 timer2:1 usart2:1 adc1:1". APB2 begins at
    0x40010000 (H7: the same), the G0 and C0 have one APB."""
    names = set(re.findall(r"(?m)^(\w+): ", platform))
    one = FAMILIES.get(load(chip)["family"]) in ("g0", "c0")
    out = ["adc1:1"] if "adc1" in names else []
    for p in load(chip)["peripherals"]:
        unit = f"timer{p['name'][3:]}" if p.get("kind") == "timer" else p["name"].lower() if p.get("kind") == "usart" else ""
        if unit in names:
            out.append(f"{unit}:{1 if one or not 0x40010000 <= p['address'] < 0x40020000 else 2}")
    return " ".join(out)


def i2c_rate(chip: str, bus: str, hclk: int, timer_hz=None) -> tuple | None:
    """What SocketI2C.cs `Rate` needs for an I2C unit's clock rate: (kind, clock in Hz, register, RCC register, shift of the APB1
    prescaler). The units run from APB1 (their reset choice); the H7's APB clock is half of the scenario's timer_hz."""
    d = load(chip)
    fam = d["family"][5:].lower()
    unit = {p["name"]: p["address"] for p in d["peripherals"]}
    if bus.upper() not in unit:
        return None
    at = unit[bus.upper()]
    if fam in ("f1", "f4"):
        return "v1", 0, at + 4, 0, 0
    if not hclk:   # ClockTree.cs knows the unit's clock: 0 Hz and the unit's number
        return "v2", 0, at + 0x10, 0, int(bus[-1])
    if fam == "h7":
        return ("v2", int(timer_hz) // 2, at + 0x10, 0, 0) if timer_hz else None
    return "v2", int(hclk), at + 0x10, unit["RCC"] + 8, {"f7": 10, "l4": 8, "g4": 8, "g0": 12, "c0": 12}[fam]


def spi_rate(chip: str, bus: str) -> tuple | None:
    """What SocketSPI.cs `Rate` needs for an SPI unit's clock rate: (kind, register with the divider, its shift, RCC register, shift of the
    unit's APB prescaler). SPI1, 4, 5 and 6 are on APB2, on the G0 and C0 all are on the one APB; SPI1..3 of the H7 run from PLL1 Q (reset value)."""
    d = load(chip)
    fam = d["family"][5:].lower()
    unit = {p["name"]: p["address"] for p in d["peripherals"]}
    if bus.upper() not in unit:
        return None
    at, rcc, apb2 = unit[bus.upper()], unit["RCC"], bus[-1] not in "23"
    if fam == "h7":
        return ("stm32h7", at + 8, 28, rcc + 0x30, 0) if bus[-1] in "123" else None
    cfgr, shifts = {"f1": (4, (8, 11)), "f4": (8, (10, 13)), "f7": (8, (10, 13)), "l4": (8, (8, 11)), "g4": (8, (8, 11)), "g0": (8, (12, 12)), "c0": (8, (12, 12))}[fam]
    return "stm32", at, 3, rcc + cfgr, shifts[apb2]


def clock_gates(chip: str, platform: str) -> str:
    """The units of a generated platform text with their clock enable bits, for ClockGate.cs: "30,0,gpioPortA ...". The RTC
    is left out (its enable differs within the L4 line, and the backup domain has a switch of its own), and so is the flash
    controller, which is on after a reset."""
    names = set(re.findall(r"(?m)^(\w+): ", platform))
    out = []
    for p in load(chip)["peripherals"]:
        low = p["name"].lower()
        unit = {"gpio": f"gpioPort{p['name'][4:]}", "timer": f"timer{p['name'][3:]}", "afio": "afioRegs", "eth": "ethernet", "otg": "usb" if low == "usb_otg_fs" else low}.get(p["kind"], "can1" if low == "can" else low.replace("fdcan", "can"))
        if "enable" in p and unit in names and p["kind"] not in ("rtc", "dmamux", "flash"):
            out.append(f"{p['enable'][0]:x},{p['enable'][1]},{unit}")
    return " ".join(out)


def usb_unit(chip: str) -> tuple | None:
    """(kind, address, interrupt, what ChipSetup.cs asks of its pins) of the chip's full-speed USB unit: "otg" (Stm32Otg.cs) or "usb" (Stm32UsbFs.cs, in the platform
    already); None without one. The pins are PA11 and PA12: with AF10 on the F4 and L4 (data sheets, alternate functions), the unit's own once it is on elsewhere."""
    d = load(chip)
    p = next((p for p in d["peripherals"] if p["name"] in ("USB_OTG_FS", "USB")), None)
    if not p:
        return None
    a = next(q["address"] for q in d["peripherals"] if q["name"] == "GPIOA")
    needs = ";".join(f"{sig}:{a:x},{3 << 2 * n:x},{2 << 2 * n:x}&{a + 0x24:x},{15 << 4 * (n - 8):x},{10 << 4 * (n - 8):x}" for sig, n in (("DM", 11), ("DP", 12)))
    return p["kind"], p["address"], d["interrupts"][p["irqs"]["GLOBAL" if p["kind"] == "otg" else "LP"]], needs if FAMILIES.get(d["family"]) in ("f4", "l4") else ""


def analog_pins(chip: str, channel) -> str:
    """ADC1 channels with the register test "analog mode" of their pin, for the ADC models: "0,PA0,40020000,3,3 ...";
    channel(pin) gives the channel or None."""
    d = load(chip)
    f1, out = FAMILIES.get(d["family"]) == "f1", []
    for p in d["peripherals"]:
        for n in range(16) if p["kind"] == "gpio" else ():
            pin = f"P{p['name'][4:]}{n}"
            if (ch := channel(pin)) is not None:
                at, bits, want = (4 * (n // 8), 15 << 4 * (n % 8), 0) if f1 else (0, 3 << 2 * n, 3 << 2 * n)
                out.append(f"{ch},{pin},{p['address'] + at:x},{bits:x},{want:x}")
    return " ".join(out)


def _field(regs: dict, block: str, register: str, field: str) -> tuple:
    """(offset, bit, size) of a register field in a stm32-data register file."""
    r = next(i for i in regs[f"block/{block}"]["items"] if i["name"] == register)
    f = next(f for f in regs[f"fieldset/{r['fieldset']}"]["fields"] if f["name"] == field)
    return r["byte_offset"], f["bit_offset"], f["bit_size"]


def import_chip(src: Path, registers: Path) -> Path:
    """Keep the parts of a stm32-data chip file the generator uses."""
    d = json.loads(src.read_text())
    core = d["cores"][0]
    # G4: the single-bank layout is listed first, but parts leave the factory with OPTR.DBANK = 1 (RM0440): two banks
    memory = max(d["memory"], key=lambda ms: sum(m["kind"] == "flash" for m in ms)) if d["family"] == "STM32G4" else d["memory"][0]
    out = {"name": d["name"], "family": d["family"], "core": core["name"],
           "nvic_priority_bits": core.get("nvic_priority_bits") or 4,
           "memory": [{k: m[k] for k in ("name", "kind", "address", "size")} for m in memory],
           "interrupts": {i["name"]: i["number"] for i in core["interrupts"]}, "peripherals": []}
    rcc = next(p["registers"]["version"] for p in core["peripherals"] if p["name"] == "RCC")
    rcc_regs = json.loads((registers / f"rcc_{rcc}.json").read_text())
    for p in core["peripherals"]:
        if "address" not in p:
            continue
        r = p.get("registers") or {}
        q = {"name": p["name"], "address": p["address"], "kind": r.get("kind"), "version": r.get("version"),
             "block": r.get("block")}
        irqs = {i["signal"]: i["interrupt"] for i in p.get("interrupts", [])}
        if irqs:
            q["irqs"] = irqs
        if en := (p.get("rcc") or {}).get("enable"):
            q["enable"] = list(_field(rcc_regs, "RCC", en["register"], en["field"])[:2])
        if r.get("kind") == "timer":
            q["pins"] = [[x["pin"], x["signal"], x.get("af")] for x in p.get("pins", [])]
        if r.get("kind") in SIGNALS:
            q["pins"] = [[x["pin"], x["signal"], x.get("af")] for x in p.get("pins", []) if x["signal"] in SIGNALS[r["kind"]]]
            if af := p.get("afio"):
                _, bit, size = _field(json.loads((registers / "afio_f1.json").read_text()), "AFIO", af["register"], af["field"])
                q["remap"] = [[bit, size, v["value"], v["pins"]] for v in af["values"]]
        out["peripherals"].append(q)
    DATA.mkdir(parents=True, exist_ok=True)
    dst = DATA / f"{d['name']}.json"
    dst.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True) + "\n")
    return dst


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m simora.stm32gen", description=__doc__.split("\n\n")[0])
    ap.add_argument("chip", nargs="*", help="chip name (STM32F103C8), or stm32-data chip files with --import")
    ap.add_argument("--import", dest="imp", action="store_true", help="import stm32-data chip files")
    ap.add_argument("--registers", type=Path, help="with --import: stm32-data register files")
    ap.add_argument("--list", action="store_true", help="list the chips there is data for")
    ap.add_argument("--timer-hz", type=int)
    ap.add_argument("--systick-hz", type=int)
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(f"{c}  {family_of('stm32:' + c) or '-'}" for c in chips()))
        return 0
    if a.imp:
        for f in a.chip:
            print(import_chip(Path(f), a.registers or Path(f).parent))
        return 0
    try:
        for c in a.chip:
            sys.stdout.write(generate(c, a.timer_hz, a.systick_hz))
    except ValueError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
