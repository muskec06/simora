# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What Simora says a firmware does with its pins (simora/pinscan.py) against what is known of the firmware: python checks/pin_scan.py [--jobs 2] [env ...]
The sketch of spikes/own-arduino on every board where it is built: chip select, PWM pin and SPI unit from its gen.py, the I2C and console pins from the cores' board
files (WANT), the analog pins where the chip tells them. A pin that the sketch does not use must not be named.
The sketch of spikes/restart, which starts the chip again for ever because its sensor is missing, at once ("_now") or after 300 ms: its I2C bus must be found too."""
import argparse
import importlib.util
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.init import board_keys, find, listen  # noqa: E402
from simora.pinscan import Scan  # noqa: E402

SPIKE, AGAIN = ROOT / "spikes" / "own-arduino", ROOT / "spikes" / "restart"
# board: (SDA, SCL), SCK, MOSI, console TX, and TX of the second UART, by the variant files of the Arduino cores and the build flags of the sketch
ARDUINO_ST = (("PB7", "PB6"), "PA5", "PA7")
WANT = {"esp32": (("GPIO21", "GPIO22"), "GPIO18", "GPIO23", "GPIO1", "GPIO17"), "esp32s3": (("GPIO8", "GPIO9"), "GPIO12", "GPIO11", "GPIO43", None),
        "esp32c3": (("GPIO4", "GPIO5"), "GPIO6", "GPIO7", "GPIO21", "GPIO9"), "esp32c5": (("GPIO4", "GPIO5"), "GPIO6", "GPIO7", "GPIO11", "GPIO9"),
        "esp32c6": (("GPIO4", "GPIO5"), "GPIO6", "GPIO7", "GPIO16", "GPIO9"), "nrf52840_dk": (("P0.26", "P0.27"), "P0.25", "P0.23", "P0.06", None),
        "bluepill_f103c8": (*ARDUINO_ST, "PA9", "PA2"), "blackpill_f411ce": (*ARDUINO_ST, "PA9", "PA2"), "nucleo_l476rg": (*ARDUINO_ST, "PA2", "PA9"),
        "nucleo_g071rb": (*ARDUINO_ST, "PA2", "PA9"), "nucleo_c071rb": (*ARDUINO_ST, "PA2", "PA9"), "nucleo_g474re": (("PB9", "PB8"), "PA5", "PA7", "PA2", "PA9"),
        "nucleo_f767zi": (*ARDUINO_ST, "PD8", "PD5"), "nucleo_h743zi": (*ARDUINO_ST, "PD8", "PD5"), "zero": (("PA22", "PA23"), "PB11", "PB10", "PB22", "PA10")}


def pins_of_the_sketch() -> dict:
    spec = importlib.util.spec_from_file_location("gen", SPIKE / "gen.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)   # writes the scenarios again, the same
    return {**dict.fromkeys(gen.STM32, gen.S), **{k: v[2] for k, v in gen.ESP.items()}, "nrf52840_dk": gen.NRF, "zero": gen.SAM}


def one(env: str, pins: dict) -> tuple:
    def pad(p: str) -> str:
        return f"P{p[1]}.{int(p[3:]):02}" if p[1:2].isdigit() else p
    p = find(SPIKE, env, None, lambda s: None, writes=False)
    board, _ = board_keys(p)
    scan = Scan(board)
    with tempfile.TemporaryDirectory(prefix="simora-scan-") as t:
        listen(p, board, Path(t), scan)
    got, buses, (i2c, sck, mosi, tx, tx2) = scan.found["pins"], scan.found["buses"], WANT[env]
    problems = [f"{pad(pin)}: {got.get(pad(pin))!r}, not {want}" for pin, want in ((pins["cs"], "output"), (tx, " TX"), *([(tx2, " TX")] if tx2 else []))
                if not (got.get(pad(pin)) or "").endswith(want)]
    # The F767 comes to its PWM after 4 s without its display, when nobody looks any more (docs/lessons.md, "setClock")
    if env != "nucleo_f767zi" and not (got.get(pad(pins["wave"])) or "").startswith(("PWM", "TIM", "TCC")):
        problems.append(f"{pad(pins['wave'])}: {got.get(pad(pins['wave']))!r}, not PWM")
    if buses.get(pins["i2c"]) != dict(zip(("sda", "scl"), i2c, strict=True)):
        problems.append(f"I2C: {buses}")
    if [buses.get(pins["spi"], {}).get(k) for k in ("sck", "mosi")] != [sck, mosi]:
        problems.append(f"SPI: {buses}")
    if board["engine"] != "renode" and any(got.get(pins[k]) != "analog" for k in "ab"):
        problems.append(f"analog: {[got.get(pins[k]) for k in 'ab']}")
    if len(got) > (15 if env == "zero" else 13):   # two UARTs, two analog pins, I2C, SPI, chip select, PWM: nothing else was touched (the Zero's core sets up two LEDs)
        problems.append(f"{len(got)} pins named: {got}")
    return env, problems, len(got)


def again(env: str) -> tuple:
    p = find(AGAIN, env, None, lambda s: None, writes=False)
    board, _ = board_keys(p)
    scan = Scan(board)
    with tempfile.TemporaryDirectory(prefix="simora-scan-") as t:
        told = listen(p, board, Path(t), scan)
    got, wires = scan.found["pins"], dict(zip(("sda", "scl"), WANT[env.rpartition("_")[0]][0], strict=True))
    problems = [] if list(scan.found["buses"].values()) == [wires] else [f"I2C: {scan.found['buses']}, not {wires}"]
    if not any("started again" in x for x in told["stopped"]):
        problems.append(f"no restart told: {told}")
    if len(got) != 5:   # the bus, the console and the LED
        problems.append(f"{len(got)} pins named: {got}")
    return env, problems, len(got)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("envs", nargs="*")
    a = ap.parse_args()
    pins = pins_of_the_sketch()
    envs = a.envs or [*WANT, *(f"{e}_{how}" for e in ("esp32", "esp32c3", "esp32c6", "blackpill_f411ce", "nucleo_g071rb", "nrf52840_dk") for how in ("now", "later"))]
    envs = [e for e in envs if ((SPIKE if e in WANT else AGAIN) / ".pio" / "build" / e / "firmware.elf").exists()]
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda e: one(e, pins[e]) if e in WANT else again(e), envs))
    for env, problems, n in results:
        print(("ok   " if not problems else "FAIL ") + f"{env:18} {n} pins" + "".join("\n     " + p for p in problems))
    print(f"pin scan: {sum(not p for _, p, _ in results)} of {len(results)} firmwares")
    return 0 if results and not any(p for _, p, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
