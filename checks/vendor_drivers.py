# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""docs/drivers.md: buses through the vendors' own drivers, as the runs show them. Each app prints one line per bus and way ("I2C DMA ok"), which its
scenario expects; a column of the table is a scenario that passed while its twin failed. Build the apps first (pio run in the spike).
    python3 checks/vendor_drivers.py [--check]      all of them, three at a time; --check compares, writes nothing"""
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "drivers.md"
SETS = [("STM32: ST's HAL", "own-stm32", "hal", "STM32Cube of the PlatformIO platform `ststm32`; `HAL_x_...`, `HAL_x_..._IT` and `HAL_x_..._DMA`",
         {"I2C": "24LC256: 16 bytes to a page, asked until it has written, read back", "SPI": "W25Q32: identity, 32 bytes programmed, read back both ways",
          "UART": "8 characters received and sent back", "ADC": "one pin; with DMA two pins in turn, circular", "PWM": "TIM1: 25 %, 50 % set in the interrupt, 70 % the last of four widths by DMA"})]
HOW = {"POLL": "polled", "IT": "interrupt", "DMA": "DMA"}


def run(scenario: Path):
    with tempfile.TemporaryDirectory() as out:
        code = subprocess.run([sys.executable, "-m", "simora", "run", str(scenario), "--out", out], cwd=ROOT, capture_output=True).returncode
        log = Path(out) / "uart.log"
        return code, log.read_text(errors="replace") if log.exists() else ""


def section(title, spike, kind, drivers, buses):
    files = sorted((ROOT / "spikes" / spike / "sim").glob(f"scenario-{kind}_*.yaml"))
    with ThreadPoolExecutor(3) as pool:
        got = dict(zip(files, pool.map(run, files)))
    good = [f for f in files if not f.stem.endswith("-fail")]
    wrong = [f.name for f, (code, _) in got.items() if code != (1 if f.stem.endswith("-fail") else 0)]
    chips = [re.search(r"_([a-z]\d{3})", f.stem)[1].upper() for f in good]
    rows = []
    for bus, what in buses.items():
        for how, name in HOW.items():
            cells = [("yes" if re.search(rf"(?m)^{bus} {how} (ok|[\d ]+)\r?$", got[f][1]) and got[f][0] == 0 else "**no**") for f in good]
            rows.append(f"| {bus} | {name} | " + " | ".join(cells) + " |")
    text = [f"## {title}", "", f"Drivers: {drivers}. Scenarios: spikes/{spike}/sim/scenario-{kind}_*.yaml, each with a twin that fails.", "",
            "| Bus | How | " + " | ".join(chips) + " |", "| --- | --- |" + " --- |" * len(chips), *rows, "",
            *(f"- {bus}: {what}." for bus, what in buses.items())]
    return "\n".join(text) + "\n", wrong


def main():
    text = ("# Buses through the vendors' own drivers\n\nMade from runs by `python3 checks/vendor_drivers.py`; do not edit. The apps use no Verino. \"yes\": the driver did "
            "the transfer\nand the scenario saw the right data in the simulator; nothing here was compared with a real board.\n")
    failed = []
    for args in SETS:
        part, wrong = section(*args)
        text += "\n" + part
        failed += wrong
    for name in failed:
        print("wrong result:", name)
    if "--check" in sys.argv:
        failed += [] if OUT.exists() and OUT.read_text() == text else ["docs/drivers.md is not what the runs say"]
    elif not failed:
        OUT.write_text(text)
    print("drivers:", "ok" if not failed else f"{len(failed)} wrong")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
