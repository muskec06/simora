# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""docs/drivers.md: buses through the vendors' own drivers, as the runs show them. Each app prints one line per bus and way ("I2C DMA ok"), which its
scenario expects; a column of the table is a scenario that passed while its twin failed. Build the apps first (pio run in the spike).
    python3 checks/vendor_drivers.py [--check] [spike ...]      three at a time; --check compares, writes nothing; without a spike's name: all"""
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "drivers.md"
STM_HOW = {"POLL": "polled", "IT": "interrupt", "DMA": "DMA"}
IDF_HOW = {"POLL": "waits", "IT": "interrupt, callback or queue", "DMA": "DMA"}
# title, spike, start of the scenarios' names, drivers, ways by name, buses (what the app does, the ways it does it)
SETS = [("STM32: ST's HAL", "own-stm32", "hal_", "STM32Cube of the PlatformIO platform `ststm32`; `HAL_x_...`, `HAL_x_..._IT` and `HAL_x_..._DMA`", STM_HOW,
         {"I2C": "24LC256: 16 bytes to a page, asked until it has written, read back", "SPI": "W25Q32: identity, 32 bytes programmed, read back both ways",
          "UART": "8 characters received and sent back", "ADC": "one pin; with DMA two pins in turn, circular", "PWM": "TIM1: 25 %, 50 % set in the interrupt, 70 % the last of four widths by DMA"}),
        ("ESP32 family: ESP-IDF's drivers", "own-idf", "", "ESP-IDF 6.1.1 (`i2c_master`, `spi_master`, `uart`, `esp_adc`, `ledc`)", IDF_HOW,
         {"I2C": ("24LC256: 16 bytes to a page, asked until it has written, read back; waiting, and with a transaction queue and a callback", "POLL IT"),
          "SPI": ("W25Q32: identity, 32 bytes programmed, read back; `spi_device_polling_transmit`, queued without DMA, queued with DMA", "POLL IT DMA"),
          "UART": ("8 characters received and sent back; read with a time limit, and from the driver's event queue", "POLL IT"),
          "ADC": ("two pins, in millivolts through the calibration (the ESP32-S3 has none in its eFuse here: raw codes); one-shot, and continuous with DMA", "POLL DMA"),
          "PWM": ("25 % set; faded to 70 % by the unit, whose interrupt calls back", "POLL IT")}),
        ("Arduino: one sketch for all", "own-arduino", "", "the Arduino cores for STM32, ESP32 and nRF5 of PlatformIO, and two libraries of its registry as they are: "
         "Adafruit BME280 2.3.0 and Adafruit SSD1306 2.5.18 (with Adafruit GFX and BusIO)", {"CORE": "the core's calls", "LIB": "library"},
         {"I2C": ("`Wire`, 24LC256: 16 bytes to a page, asked until it has written, read back", "CORE"),
          "SPI": ("`SPI`, W25Q32: identity, 16 bytes programmed, read back", "CORE"),
          "UART": ("the second UART (`Serial1`): a Modbus RTU meter answers", "CORE"),
          "ADC": ("`analogRead` of two pins; on the ESP32 family also `analogReadMilliVolts` (not on the ESP32-S3, whose eFuse has no calibration here)", "CORE"),
          "PWM1": ("`analogWrite(64)`: 25 % at the core's frequency", "CORE"), "PWM2": ("`analogWrite(179)`: 70 %", "CORE"),
          "BME280": ("the library reads 23.5 C, 40 % and 1000 hPa, as the scenario set them", "LIB"),
          "SSD1306": ("the library draws a frame, a filled box and three letters; the dots are counted on the display", "LIB")})]
# (spike, bus, chip): what stands in the table where a row cannot run, and why
GAPS = {("own-arduino", "UART", "NRF52840"): ("none", "the nRF5 core has one UART, which is the console"),
        ("own-arduino", "SSD1306", "H743"): ("not built", "Adafruit GFX 2.0.1 does not compile for the STM32H7: the core's `portClearRegister()` names `BRR`, a register this line has not")}


def run(scenario: Path):
    with tempfile.TemporaryDirectory() as out:
        code = subprocess.run([sys.executable, "-m", "simora", "run", str(scenario), "--out", out], cwd=ROOT, capture_output=True).returncode
        log = Path(out) / "uart.log"
        return code, log.read_text(errors="replace") if log.exists() else ""


def chip(name: str) -> str:
    return (re.search(r"_([a-z]\d{3})", name) or re.search(r"-(esp32\w*|nrf\d+)", name))[1].upper()


def section(title, spike, kind, drivers, ways, buses):
    files = sorted((ROOT / "spikes" / spike / "sim").glob(f"scenario-{kind}*.yaml"))
    with ThreadPoolExecutor(3) as pool:
        got = dict(zip(files, pool.map(run, files)))
    good = [f for f in files if not f.stem.endswith("-fail")]
    wrong = [f.name for f, (code, _) in got.items() if code != (1 if f.stem.endswith("-fail") else 0)]
    chips = [chip(f.stem) for f in good]
    rows = []
    buses = {bus: what if isinstance(what, tuple) else (what, " ".join(ways)) for bus, what in buses.items()}
    for bus, (_, does) in buses.items():
        for how, name in ((h, n) for h, n in ways.items() if h in does.split()):
            row = re.compile(rf"(?m)^{bus} {how} (ok|[\d. ]+(raw, ([-\d ]+mV|E .*not burnt))?)\r?$")
            cells = ["yes" if row.search(got[f][1]) and got[f][0] == 0 else GAPS.get((spike, bus, c), ["**no**"])[0] for f, c in zip(good, chips)]
            rows.append(f"| {bus} | {name} | " + " | ".join(cells) + " |")
    text = [f"## {title}", "", f"Drivers: {drivers}. Scenarios: spikes/{spike}/sim/scenario-{kind}*.yaml, each with a twin that fails.", "",
            "| Bus | How | " + " | ".join(chips) + " |", "| --- | --- |" + " --- |" * len(chips), *rows, "",
            *(f"- {bus}: {what}." for bus, (what, _) in buses.items()), *(f"- {c}, {bus}: {why}." for (at, bus, c), (_, why) in GAPS.items() if at == spike)]
    return "\n".join(text) + "\n", wrong


def main():
    text = ("# Buses through the vendors' own drivers\n\nMade from runs by `python3 checks/vendor_drivers.py`; do not edit. The apps use no Verino. \"yes\": the driver did "
            "the transfer\nand the scenario saw the right data in the simulator; nothing here was compared with a real board.\n")
    failed, asked = [], [a for a in sys.argv[1:] if not a.startswith("-")]
    old = OUT.read_text() if OUT.exists() else ""
    for args in SETS:
        if asked and args[1] not in asked:   # its part stays as it is
            part, wrong = f"## {args[0]}\n" + old.split(f"## {args[0]}\n")[1].split("\n## ")[0].rstrip("\n") + "\n", []
        else:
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
