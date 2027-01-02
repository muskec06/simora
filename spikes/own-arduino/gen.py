# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes platformio.ini and the scenarios of this spike: python3 spikes/own-arduino/gen.py. The pins are those of src/main.cpp."""
from pathlib import Path

HERE = Path(__file__).parent
S = dict(cs="PA4", a="PA0", b="PA1", wave="PA8", i2c="i2c1", spi="spi1")
E = dict(cs="GPIO10", a="GPIO3", b="GPIO1", wave="GPIO0", i2c="i2c0", spi="spi2")
PA2, PA9, PD5 = ("PA3", "PA2", 2), ("PA10", "PA9", 1), ("PD6", "PD5", 2)   # the second UART of a board: RX, TX, number
# board: engine lines, pins, second UART, the twin's fault
STM32 = {"bluepill_f103c8": ("stm32:STM32F103C8", "usart1", 8, PA2, "i2c"), "blackpill_f411ce": ("stm32:STM32F411CE", "usart1", 25, PA2, "spi"),
         "nucleo_l476rg": ("stm32:STM32L476RG", "usart2", 0, PA9, "uart"), "nucleo_g071rb": ("stm32:STM32G071RB", "lpuart1", 0, PA9, "adc"),
         "nucleo_g474re": ("stm32:STM32G474RE", "lpuart1", 24, PA9, "bme"), "nucleo_c071rb": ("stm32:STM32C071RB", "usart2", 0, PA9, "oled"),
         "nucleo_f767zi": ("simora:stm32f767.repl", "usart3", 0, PD5, "spi"), "nucleo_h743zi": ("simora:stm32h743.repl", "usart3", 8, PD5, "i2c")}
ESP = {"esp32": ("esp32dev", "qemu", dict(E, cs="GPIO5", a="GPIO34", b="GPIO35", wave="GPIO25", spi="spi3"), "uart"),
       "esp32s3": ("esp32-s3-devkitc-1", "qemu", dict(E, a="GPIO1", b="GPIO2", wave="GPIO21"), "adc"),
       "esp32c3": ("esp32-c3-devkitm-1", "qemu", E, "bme"), "esp32c5": ("esp32-c5-devkitc-1", "esp-emu", E, "oled"),
       "esp32c6": ("esp32-c6-devkitc-1", "esp-emu", E, "spi")}
NRF = dict(cs="P0.22", a="P0.3", b="P0.4", wave="P0.14", i2c="i2c1", spi="spi2")
SAM = dict(cs="PA18", a="PA2", b="PB8", wave="PA9", i2c="sercom3", spi="sercom4")
TWIN = {"i2c": "the EEPROM answers at 0x51, the sketch asks 0x50", "spi": "the flash hangs on another chip select", "uart": "the meter is unit 2, the sketch asks unit 1",
        "adc": "the pin has 1.5 V", "bme": "it is 25.5 degrees", "oled": "the display answers at 0x3D, the library asks 0x3C"}
A, B = 1.0, 2.0   # V

NO_DISPLAY = ("nucleo_h743zi",)   # Adafruit GFX does not compile there with this core (4.30100.0)

ini = ["; Simora phase 31/02c, written by gen.py: one Arduino sketch without Verino, two libraries of PlatformIO's registry as they are.", "[env]", "framework = arduino",
       "lib_deps =", "  adafruit/Adafruit BME280 Library@2.3.0", "  adafruit/Adafruit SSD1306@2.5.18", "  adafruit/Adafruit GFX Library@2.0.1",
       "  adafruit/Adafruit BusIO@1.17.4", "  adafruit/Adafruit Unified Sensor@1.2.0", "",
       "[stm32]", "platform = ststm32@20.1.0", "platform_packages = platformio/toolchain-gccarmnoneeabi@~1.120301.0"]


def adc(chip: str) -> str:
    if chip == "nrf52840_dk":   # the core's default: 0.6 V, gain 1/5 (wiring_analog_nRF52.c), read with 12 bit
        return " ".join(f"{int(v / 3.0 * 4096)}" for v in (A, B)) + "\\b"
    if chip == "zero":   # the core's default: VDDANA / 2 with a gain of 1/2 (wiring_analog.c); data sheet 32.6.5
        return " ".join(f"{int(v / 3.3 * 4096)}" for v in (A, B)) + "\\b"
    if chip in STM32:   # 12 bit, VDDA 3.3 V
        return " ".join(f"{round(v / 3.3 * 4095)}" for v in (A, B)) + "\\b"
    return r"\d+ \d+ raw, " + " ".join("(" + "|".join(str(n) for n in range(int(v * 1000) - 3, int(v * 1000) + 4)) + ")" for v in (A, B)) + " mV"


def scenario(chip: str, engine: str, pins: dict, uart: int | str, fault: str):
    for twin in (False, True):
        bad = fault if twin else ""
        row = lambda text, within="3s": f"  - expect: {{uart: '{text}', within: {within}, new: false}}\n"   # noqa: E731
        steps = row("I2C CORE ok") + row("SPI CORE ok") + (row("UART CORE ok") if uart else "") + row("ADC CORE " + adc(chip))
        steps += row(r"BME280 LIB 23\.5 40 1000\b") + row("SSD1306 LIB " + ("not built" if chip in NO_DISPLAY else "ok"))
        steps += "" if chip in NO_DISPLAY else ("  - expect: {display: {device: oled, powered: true, lit: {min: 128, max: 128}, region: [0, 0, 128, 1]}}   # the frame's top edge\n"
                  "  - expect: {display: {device: oled, lit: {min: 240, max: 240}, region: [10, 20, 30, 8]}}\n"
                  "  - expect: {display: {device: oled, lit: {min: 36, max: 36}, region: [60, 40, 18, 8]}}   # o, w and n have 12 dots each (glcdfont.c)\n")
        hz = [62000, 63500] if chip == "nrf52840_dk" else [725, 740] if chip == "zero" else [990, 1010]   # nRF core: 255 clocks of 16 MHz; SAMD core: 65536 of 48 MHz
        for name, part in (("PWM1", 64), ("PWM2", 179)):
            duty, off = part / 2.55, 6.3 if hz[0] > 1e4 else 1   # Renode's edges come in whole microseconds, a sixteenth of the nRF's period
            steps += row(f"{name} CORE ok") + f"  - expect: {{pwm: {{pin: {pins['wave']}, duty: [{duty - off:.1f}, {duty + off:.1f}], hz: {hz}}}, within: 1s}}\n"
        head = (f"# Failing twin of scenario-{chip}.yaml: {TWIN[bad]}, must fail at its row.\n" if twin else
                f"# Phase 31/02c: Wire, SPI, Serial1, analogRead, analogWrite and two libraries in an Arduino sketch, without Verino. Build first: pio run -e {chip}\n")
        i2c = {"eeprom": ("eeprom_24lc256", 0x51 if bad == "i2c" else 0x50, ""),
               "bme280": ("bme280", 0x76, f", set: {{temperature_c: {25.5 if bad == 'bme' else 23.5}, humidity_pct: 40, pressure_pa: 100000}}"),
               "oled": ("ssd1306", 0x3D if bad == "oled" else 0x3C, "")}
        parts = "".join(f"    - {{name: {n}, model: {m}, bus: {pins['i2c']}, address: 0x{at:02X}{more}}}\n" for n, (m, at, more) in i2c.items())
        parts += f"    - {{name: flash, model: w25q32, bus: {pins['spi']}, cs: {pins['a' if bad == 'spi' else 'cs']}}}\n"
        meter = (f"services:\n  modbus:\n    uart: {uart}\n    devices:\n      meter: {{unit: {2 if bad == 'uart' else 1}, input: {{start: 0, values: [2301, 500]}}}}\n" if uart else "")
        (HERE / "sim" / f"scenario-{chip}{'-fail' if twin else ''}.yaml").write_text(
            f"{head}board:\n  name: own-arduino-{chip.replace('_', '-')}\n{engine}  parts:\n{parts}{meter}firmware: ../.pio/build/{chip}/firmware.elf\ntimeout: 15s\nsteps:\n"
            f"  - analog: {{{pins['a']}: {1.5 if bad == 'adc' else A}, {pins['b']}: {B}}}\n{steps}")


for board, (platform, console, crystal, (rx, tx, number), fault) in STM32.items():
    ini += ["", f"[env:{board}]", "extends = stm32", f"board = {board}", f"build_flags = -DPEER_RX={rx} -DPEER_TX={tx}" + (" -DNO_DISPLAY" if board in NO_DISPLAY else ""),
            *(["lib_ignore = Adafruit SSD1306, Adafruit GFX Library   ; the core's portClearRegister() asks a BRR of the H7, which has none"] if board in NO_DISPLAY else [])]
    scenario(board, f"  engine: renode\n  platform: {platform}\n  uart: {console}\n" + (f"  hse_hz: {crystal * 1_000_000}\n" if crystal else ""), S, number, fault)
for chip, (board, engine, pins, fault) in ESP.items():
    ini += ["", f"[env:{chip}]", "platform = espressif32@9.0.0", f"board = {board}"]
    buses = ("  buses: {i2c0: {sda: GPIO4, scl: GPIO5}, spi2: {sck: GPIO6, mosi: GPIO7, miso: GPIO2}, uart1: {tx: GPIO9, rx: GPIO8}}\n" if engine == "esp-emu" else "")
    scenario(chip, f"  engine: {engine}\n  machine: {chip}\n{buses}", pins, 1, fault)
ini += ["", "; the core has one UART on this board, the console", "[env:nrf52840_dk]", "platform = nordicnrf52@11.1.0", "board = nrf52840_dk", "build_flags = -DNO_PEER"]
scenario("nrf52840_dk", "  engine: renode\n  platform: platforms/cpus/nrf52840.repl\n  uart: uart0\n", NRF, 0, "adc")
ini += ["", "[env:zero]", "platform = atmelsam@9.1.0", "board = zero"]
scenario("zero", "  engine: renode\n  platform: samd21:ATSAMD21G18A\n  uart: sercom5\n", SAM, "sercom0", "spi")
(HERE / "platformio.ini").write_text("\n".join(ini) + "\n")
