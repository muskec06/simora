# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How fast a firmware wears its flash out (phase 24/01).

The engines tell every sector erase: Renode in renode.log (`flash erase 0x<address> 0x<size>`: FlashTell.cs, Stm32Flash.cs, NrfPower.cs,
ImxrtFlexSpi.cs), QEMU by its trace event m25p80_flash_erase in qemu.log. A flash sector takes a number of erases (the data sheets below), so

    life of a sector = endurance x (time from its first erase to its last) / (erases after the first)

at the pace of this run; when it has been quiet for longer than that pace, the quiet time counts instead. The first erase only starts the clock, and a
sector counts from three erases on: what happens once at the first start says nothing about a pace. A run that is shorter than two rounds through the settings area tells nothing either.
"""
import os
import re

YEAR_S = 365.25 * 86400
MIN_ERASES = 3
TELL_FROM = 6   # erases of one sector before the hint speaks unasked: an update erases its state sector a few times
SHORT_YEARS = 1.0   # below this, the hint and the workbench say it
# STM32: "Flash memory endurance and data retention", N_END min. 10 kcycles in the data sheets of the F103x8, F411xC, F765xx, G071x8/xB, G474xB,
# L476xx, C071x8/xB and H742xI/G. nRF52840 product specification, NVMC: n_ENDURANCE 10000. Data sheets of ESP32-WROOM-32E, ESP32-C3-MINI-1 and
# ESP32-S3-WROOM-1: program/erase cycles min. 100,000. i.MX RT1064: the figure of its serial NOR (Winbond W25Q32JV), not in NXP's data sheet.
# M031/M032: data sheet 8.7, N_ENDUR min. 20,000. SAM D21: data sheet, table 36-40, Cyc_NVM min. 25k.
ENDURANCE = {"samd21": 25_000, "numicro": 20_000, "qemu": 100_000, "imxrt": 100_000, "renode": 10_000}

RENODE = re.compile(rb"flash erase 0x([0-9A-Fa-f]+) 0x([0-9A-Fa-f]+)")
QEMU = re.compile(rb"m25p80_flash_erase \[[^\]]*\] offset = 0x([0-9a-f]+), len = (\d+)")


def endurance(board: dict) -> int:
    return ENDURANCE["samd21" if str(board.get("platform")).startswith("samd21:") else "numicro" if "numicro:" in str(board.get("platform")) else "imxrt" if "imxrt" in str(board.get("platform")) else "qemu" if board.get("engine", "renode") != "renode" else "renode"]


class FlashWear:
    """The erases of one run. `poll` reads what the engine's log gained; the log of a new engine (power cut, wake) starts again."""

    def __init__(self, board: dict):
        self.cycles, self.qemu = endurance(board), board.get("engine") == "qemu"
        self.path, self.off, self.sectors = None, 0, {}   # address -> [erases, first at, last at]

    def poll(self, path, vt: float):
        try:
            size = os.stat(path).st_size
        except (OSError, TypeError):
            return
        if path != self.path or size < self.off:
            self.path, self.off = path, 0
        if size == self.off:
            return
        with open(path, "rb") as f:
            f.seek(self.off)
            data = f.read()
        end = data.rfind(b"\n") + 1
        self.off += end
        for m in (QEMU if self.qemu else RENODE).finditer(data[:end]):
            self.erased(int(m[1], 16), vt)

    def erased(self, address: int, vt: float):
        s = self.sectors.setdefault(address, [0, vt, vt])
        s[0], s[2] = s[0] + 1, vt

    def total(self) -> int:
        return sum(s[0] for s in self.sectors.values())

    def summary(self, now: float) -> dict | None:
        """{"erases", "sectors", "endurance", "worst": {...}}; the worst sector has "life_years" once its pace is known."""
        if not self.sectors:
            return None
        address, (n, first, last) = max(self.sectors.items(), key=lambda kv: (kv[1][0], -kv[0]))
        worst = {"address": f"{address:#010x}", "erases": n}
        if n >= MIN_ERASES and last > first:
            every = max((last - first) / (n - 1), now - last)
            worst.update(every_s=round(every, 3), life_years=float(f"{self.cycles * every / YEAR_S:.3g}"))
        return {"erases": self.total(), "sectors": len(self.sectors), "endurance": self.cycles, "worst": worst}

    def note(self, now: float, years: float | None = None) -> str:
        """What to say when the most used sector would not last `years` (the scenario's), or unasked SHORT_YEARS, else ""."""
        w = (self.summary(now) or {}).get("worst", {})
        life = w.get("life_years")
        if life is None or life >= (years or SHORT_YEARS) or (years is None and w["erases"] < TELL_FROM):
            return ""
        return (f"the firmware erases the flash sector at {w['address']} every {w['every_s']:.3g} s: at this pace it is worn out after {life_text(life)} "
                f"({self.cycles:,} cycles, data sheet): save less often, or only what changed")


def life_text(years: float) -> str:
    days = years * YEAR_S / 86400
    return f"{years:.1f} years" if years >= 1 else f"{days:.0f} days" if days >= 2 else f"{days * 24:.1f} hours"
