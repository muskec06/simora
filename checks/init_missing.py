# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora init` on firmware whose I2C or SPI part is not on the board: python checks/init_missing.py [case ...]   (the spikes must be built: scripts/scenarios.sh, or pio run)
Per case: init names the bus and the address that nobody answered, or the chip select under which no part heard anything, and so does the hint of a run that fails. The twin: with the line of the scenario's comment
taken in as it stands, and the board's own part as its model, the same run no longer says so."""
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# folder of the ELF, --board, the bus and address (or chip select) that the firmware's source asks, the part it is written for, and what else init must say
CASES = {
    "idf-c3": ("imu/.pio/build/esp32c3", "esp32c3", "i2c0", 0x68, "mpu9250", "ESP_ERROR_CHECK failed"),      # ESP-IDF's i2c_basic, QEMU
    "idf-c6": ("imu/.pio/build/esp32c6", "esp32c6", "i2c0", 0x68, "mpu9250", "ESP_ERROR_CHECK failed"),      # the same on esp-emulator
    "cube-f411": ("imu/.pio/build/cube_blackpill", "STM32F411CE", "i2c1", 0x68, "mpu9250", "the firmware stands still in Error_Handler"),
    "hal-f411": ("own-stm32/.pio/build/hal_blackpill_f411ce", "STM32F411CE", "i2c1", 0x50, "eeprom_24lc256", ""),  # ST's HAL, Renode, I2C v1
    "hal-g071": ("own-stm32/.pio/build/hal_nucleo_g071rb", "STM32G071RB", "i2c1", 0x50, "eeprom_24lc256", ""),     # I2C v2
    "bsp-m032": ("nuvoton/out/I2C_EEPROM", "NuMaker-M032SE", "i2c0", 0x50, "eeprom_24lc256", ""),                  # Nuvoton's BSP
    "nrf52840": ("i2c-air/.pio/build/nrf52840_dk", "nrf52840", "i2c0", None, "", ""),
    "imxrt1064": ("i2c-air/.pio/build/mimxrt1064_evk", "mimxrt1064", "lpi2c1", None, "", ""),
    "spi-f411": ("own-arduino/.pio/build/blackpill_f411ce", "STM32F411CE", "spi1", "PA4", "w25q32", ""),   # its I2C parts are missing too
    "spi-g071": ("own-arduino/.pio/build/nucleo_g071rb", "STM32G071RB", "spi1", "PA4", "w25q32", ""),
    "spi-nrf52840": ("own-arduino/.pio/build/nrf52840_dk", "nrf52840", "spi2", "P0.22", "w25q32", ""),
    "spi-samd21": ("own-arduino/.pio/build/zero", "ATSAMD21G18A", "sercom4", "PA18", "w25q32", ""),
    "spi-imxrt1064": ("spi/.pio/build/mimxrt1064_evk", "mimxrt1064", None, None, "", ""),
    "spi-esp32": ("own-arduino/.pio/build/esp32", "esp32", "spi3", "GPIO5", "w25q32", ""),
    "spi-s3": ("own-arduino/.pio/build/esp32s3", "esp32s3", "spi2", "GPIO10", "w25q32", ""),
    "spi-c3": ("own-arduino/.pio/build/esp32c3", "esp32c3", "spi2", "GPIO10", "w25q32", ""),
    "spi-c5": ("own-arduino/.pio/build/esp32c5", "esp32c5", "spi2", "GPIO10", "w25q32", ""),
    "spi-c6": ("own-arduino/.pio/build/esp32c6", "esp32c6", "spi2", "GPIO10", "w25q32", ""),
    "spi-idf-c5": ("own-idf/.pio/build/esp32c5", "esp32c5", "spi2", "GPIO10", "w25q32", ""),   # the unit drives the chip select itself
    "spi-idf-c6": ("own-idf/.pio/build/esp32c6", "esp32c6", "spi2", "GPIO10", "w25q32", ""),
    "spi-m032": ("spi/.pio/build/numaker_m032se", "NuMaker-M032SE", None, None, "", ""),
}
# two SPI parts on one bus of esp-emulator: folder, scenario, the part that is taken away, its chip select
TWO = {"two-c5": ("spi", "scenario-esp32c5", "adc", "GPIO3"), "two-c6": ("spi", "scenario-esp32c6", "adc", "GPIO3")}


def hint(sim: Path, name: str, text: str, part: str) -> str:
    """The hint of the scenario when it waits for a line that never comes; part: a line under board."""
    s = yaml.safe_load(text)
    if part:
        s["board"].update(yaml.safe_load(part))
    s["timeout"], s["steps"] = "6s", [{"expect": {"uart": "a line that never comes", "within": "2s"}}]
    (sim / f"{name}.yaml").write_text(yaml.safe_dump(s, sort_keys=False))
    return subprocess.run([sys.executable, "-m", "simora", "run", str(sim / f"{name}.yaml"), "--out", str(sim / name)], capture_output=True, text=True, cwd=ROOT).stdout


def log(out: Path) -> str:
    """The engine's own log of a run, on one line."""
    f = out / "qemu.log"
    return " / ".join(f.read_text(errors="replace")[:600].splitlines()) if f.exists() else "none"


def one(case: str) -> tuple:
    folder, board, bus, address, model, also = CASES[case]
    with tempfile.TemporaryDirectory(prefix="simora-missing-") as t:
        for f in (ROOT / "spikes" / folder).iterdir():
            if f.suffix in (".elf", ".bin"):
                shutil.copy2(f, t)
        (Path(t) / "firmware.elf").rename(Path(t) / "app.elf")
        r = subprocess.run([sys.executable, "-m", "simora", "init", str(Path(t) / "app.elf"), "--board", board], capture_output=True, text=True, cwd=ROOT)
        if r.returncode:
            return case, False, (r.stderr or r.stdout).strip()[-300:]
        if case.startswith("spi"):
            return case, *spi(Path(t) / "sim", r.stdout, bus, address, model)
        named = re.findall(r"asked 0x([0-9A-F]{2}) on (\w+) and nobody answered", r.stdout)
        text = (Path(t) / "sim" / "scenario.yaml").read_text()
        line = re.search(r"(?m)^#   (parts: .*)$", text)
        if not named or not line or also not in r.stdout:
            return case, False, r.stdout.strip()[-400:]
        if address is not None and named != [(f"{address:02X}", bus)]:
            return case, False, f"named {named}"
        part = line[1] if not model else re.sub(r"model: \w+(?=[^}]*address:)", f"model: {model}", line[1])   # not the SPI part that may stand next to it
        without, given = hint(Path(t) / "sim", "without", text, ""), hint(Path(t) / "sim", "given", text, part)
        unanswered = re.compile(rf"nobody answers on {named[0][1]} at [^,]*0x{named[0][0]}")
        wrong = [why for why, bad in (("the hint without the part does not name it", not unanswered.search(without)),
                                      ("the run with the part gave no hint", "a line that never comes" not in given),
                                      ("still unanswered with the part", unanswered.search(given)),
                                      ("nothing was sent to the part", "nothing was sent" in given)) if bad]
        said = ", ".join(f"0x{a} on {b}" for a, b in named)
        return case, not wrong, said + (f" - {'; '.join(wrong)} | {part} | {' / '.join(given[-900:].splitlines())} | engine: {log(Path(t) / 'sim' / 'given')}" if wrong else "")


def spi(sim: Path, told: str, bus: str, cs: str, model: str) -> tuple:
    """The same for the chip select: (fine, what was said)."""
    text = (sim / "scenario.yaml").read_text()
    named = re.search(r"sends on (\w+) with (\S+) low and no part is there", told)
    part = re.search(r"\{name: \w+, model: \w+, bus: \w+, cs: [^}]+\}", re.sub(r"\n#\s+", " ", text))
    if not named or not part or cs and named.groups() != (bus, cs):
        return False, told.strip()[-600:]
    line = "parts: [" + (re.sub(r"model: \w+", f"model: {model}", part[0]) if model else part[0]) + "]"
    without, given = hint(sim, "without", text, ""), hint(sim, "given", text, line)
    talks = f"{named[1]}: the firmware talks with {named[2]} low"
    wrong = [why for why, bad in (("the hint without the part does not name it", talks not in without), ("the run with the part gave no hint", "a line that never comes" not in given),
                                  ("still said with the part", talks in given), ("nothing was sent to the part", "whose chip select" in given)) if bad]
    return not wrong, f"{named[2]} on {named[1]}" + (f" - {'; '.join(wrong)} | {line} | {' / '.join(given[-900:].splitlines())}" if wrong else "")


def two(case: str) -> tuple:
    """A bus with two parts of which one is missing: the hint of a failing run names the missing one's chip select, and says nothing with both."""
    folder, scenario, gone, cs = TWO[case]
    f = ROOT / "spikes" / folder / "sim" / f"{scenario}.yaml"
    both = yaml.safe_load(f.read_text())
    both["firmware"] = str((f.parent / both["firmware"]).resolve())
    one_of = {**both, "board": {**both["board"], "parts": [p for p in both["board"]["parts"] if p["name"] != gone]}}
    with tempfile.TemporaryDirectory(prefix="simora-missing-") as t:
        without, given = (hint(Path(t), name, yaml.safe_dump(s), "") for name, s in (("without", one_of), ("given", both)))
    said = re.findall(r"(spi\d): the firmware talks with (\S+) low", without)
    wrong = [why for why, bad in ((f"said {said}", said != [("spi2", cs)]), ("said with both parts", "no part is there" in given), ("no hint", "a line that never comes" not in given)) if bad]
    return case, not wrong, f"{cs} on spi2" + (f" - {'; '.join(wrong)} | {' / '.join(without[-600:].splitlines())}" if wrong else "")


def told(case: str) -> tuple:
    try:
        return two(case) if case in TWO else one(case)
    except Exception as e:   # a firmware that was not built must not hide the other cases
        return case, False, f"{type(e).__name__}: {e}"


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(told, sys.argv[1:] or [*CASES, *TWO]))
    for case, ok, said in got:
        print(f"{'ok  ' if ok else 'FAIL'} {case:10} {said}")
    sys.exit(0 if all(ok for _, ok, _ in got) else 1)
