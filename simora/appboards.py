# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Boards, example projects and the pins of each board: what the page and the assistant start from."""
from pathlib import Path




TEMPLATES = Path(__file__).parent / "web" / "templates"
EXAMPLES = Path(__file__).parent / "web" / "examples"


# Example projects: code and parts that run on the listed boards (the pin solver wires them per board).
from .appexamples import EXAMPLE_LIST, starter_try  # noqa: E402


# The boards of the first release (docs/history/phase-3.md): build env of simora/buildbase, simulated board, I2C bus
# name the parts use, and the pins the page traces and offers as buttons.
BOARDS = {
    "esp32c3": {"label": "ESP32-C3 DevKitM", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c3-devkitm-1", "i2c_pins": ("GPIO4", "GPIO5")},
    "esp32": {"label": "ESP32 DevKit", "env": "esp32", "board": {"engine": "qemu", "machine": "esp32"},
              "i2c": "i2c0", "watch": ["GPIO0", "GPIO18", "GPIO25"], "verino": "esp32dev", "i2c_pins": ("GPIO21", "GPIO22")},
    "esp32s3": {"label": "ESP32-S3 DevKitC-1", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                "i2c": "i2c0", "watch": ["GPIO0", "GPIO38"], "verino": "esp32-s3-devkitc-1", "i2c_pins": ("GPIO8", "GPIO9")},
    "esp32c5": {"label": "ESP32-C5 DevKitC-1", "env": "esp32c5", "board": {"engine": "esp-emu", "machine": "esp32c5"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO27", "GPIO28"], "verino": "esp32-c5-devkitc-1", "i2c_pins": ("GPIO8", "GPIO9")},
    "esp32c6": {"label": "ESP32-C6 DevKitC-1", "env": "esp32c6", "board": {"engine": "esp-emu", "machine": "esp32c6"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c6-devkitc-1", "i2c_pins": ("GPIO6", "GPIO7")},
    "nrf52840_dk": {"label": "nRF52840 DK", "env": "nrf52840_dk",
                    "board": {"engine": "renode", "platform": "platforms/cpus/nrf52840.repl", "uart": "uart0",
                              "systick_hz": 64_000_000},   # the chip has no other core clock; Renode's file says 72 MHz
                    "i2c": "i2c0", "watch": ["P0.11", "P0.13"], "verino": "nrf52840_dk", "i2c_pins": ("P0.26", "P0.27")},
    "mimxrt1064_evk": {"label": "i.MX RT1064 EVK", "env": "mimxrt1064_evk",
                       "board": {"engine": "renode", "platform": "platforms/boards/mimxrt1064_evk.repl", "uart": "lpuart1"},
                       "i2c": "lpi2c1", "spi": "lpspi", "watch": ["GPIO5_IO00", "GPIO1_IO09"], "verino": "mimxrt1064_evk",
                       "i2c_pins": ("GPIO1_IO17", "GPIO1_IO16")},
    "numaker_m032se": {"label": "NuMaker-M032SE", "env": "numaker_m032se", "board": {"engine": "renode", "platform": "numicro:M032SE3AE", "uart": "uart0"},
                       "i2c": "i2c0", "watch": ["PB14"], "verino": "numaker_m032se", "i2c_pins": ("PC0", "PC1")},
    "zero": {"label": "Arduino Zero", "env": "zero", "board": {"engine": "renode", "platform": "samd21:ATSAMD21G18A", "uart": "sercom5"},
             "i2c": "sercom3", "spi": "sercom", "watch": ["PA17"], "verino": "zero", "i2c_pins": ("PA22", "PA23")},
    # bare modules on the user's own PCB: the same chip and firmware as the DevKit, only their pads wired
    "esp32c3-mini1": {"label": "ESP32-C3-MINI-1 module", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                      "i2c": "i2c0", "watch": [], "verino": "esp32-c3-mini-1", "i2c_pins": ("GPIO4", "GPIO5"),
                      "template": "module"},
    "esp32c3-wroom02": {"label": "ESP32-C3-WROOM-02 module", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                        "i2c": "i2c0", "watch": [], "verino": "esp32-c3-wroom-02", "i2c_pins": ("GPIO4", "GPIO5"),
                        "template": "module"},
    "esp32s3-wroom1": {"label": "ESP32-S3-WROOM-1 module (N8R8)", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                       "i2c": "i2c0", "watch": [], "verino": "esp32-s3-wroom-1-n8r8", "i2c_pins": ("GPIO8", "GPIO9"),
                       "template": "module"},
    "esp32s3-wroom1-n8": {"label": "ESP32-S3-WROOM-1 module (N8, no PSRAM)", "env": "esp32s3",
                          "board": {"engine": "qemu", "machine": "esp32s3"},
                          "i2c": "i2c0", "watch": [], "verino": "esp32-s3-wroom-1-n8", "i2c_pins": ("GPIO8", "GPIO9"),
                          "template": "module"},
    "xiao_esp32s3": {"label": "Seeed XIAO ESP32S3", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                     "i2c": "i2c0", "watch": [], "verino": "seeed_xiao_esp32s3", "i2c_pins": ("GPIO5", "GPIO6"),
                     "template": "module"},
    "nucleo_f411re": {"label": "Nucleo-F411RE", "env": "nucleo_f411re",
                      "board": {"engine": "renode", "platform": "stm32:STM32F411RE", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f411re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_f446re": {"label": "Nucleo-F446RE", "env": "nucleo_f446re",
                      "board": {"engine": "renode", "platform": "stm32:STM32F446RE", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f446re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_g071rb": {"label": "Nucleo-G071RB", "env": "nucleo_g071rb",
                      "board": {"engine": "renode", "platform": "stm32:STM32G071RB", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_g071rb", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_c071rb": {"label": "Nucleo-C071RB", "env": "nucleo_c071rb",
                      "board": {"engine": "renode", "platform": "stm32:STM32C071RB", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_c071rb", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l476rg": {"label": "Nucleo-L476RG", "env": "nucleo_l476rg",
                      "board": {"engine": "renode", "platform": "stm32:STM32L476RG", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l476rg", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_g474re": {"label": "Nucleo-G474RE", "env": "nucleo_g474re",
                      "board": {"engine": "renode", "platform": "stm32:STM32G474RE", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_g474re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l432kc": {"label": "Nucleo-L432KC (Nucleo-32)", "env": "nucleo_l432kc",
                      "board": {"engine": "renode", "platform": "stm32:STM32L432KC", "uart": "usart2"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l432kc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "nucleo_f767zi": {"label": "Nucleo-F767ZI (Nucleo-144)", "env": "nucleo_f767zi",
                      "board": {"engine": "renode", "platform": "simora:stm32f767.repl", "uart": "usart3"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f767zi", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_h743zi": {"label": "Nucleo-H743ZI (Nucleo-144)", "env": "nucleo_h743zi",
                      "board": {"engine": "renode", "platform": "simora:stm32h743.repl", "uart": "usart3"},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_h743zi", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "bluepill_f103c8": {"label": "Blue Pill F103C8", "env": "bluepill_f103c8",
                        "board": {"engine": "renode", "platform": "stm32:STM32F103C8", "uart": "usart1"},
                        "i2c": "i2c1", "watch": [], "verino": "bluepill_f103c8", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill_f401cc": {"label": "BlackPill F401CC", "env": "blackpill_f401cc",
                         "board": {"engine": "renode", "platform": "stm32:STM32F401CC", "uart": "usart1"},
                         "i2c": "i2c1", "watch": [], "verino": "blackpill_f401cc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill": {"label": "BlackPill F411", "env": "blackpill",
                  "board": {"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1"},
                  "i2c": "i2c1", "watch": ["PA0", "PC13"], "verino": "blackpill_f411ce", "i2c_pins": ("PB7", "PB6")},
}
DEFAULT_PARTS = [{"name": "env", "model": "bme280", "address": 0x76, "set": {"temperature_c": 23.4, "humidity_pct": 48}},
                 {"name": "oled", "model": "ssd1306", "address": 0x3C}]


def family(board: str) -> str:
    """The heading of a board in the page's list."""
    if board == "blackpill" or BOARDS[board]["env"].startswith(("blackpill", "bluepill")):
        return "STM32 small boards"
    if board.startswith("nucleo"):
        return "STM32 Nucleo"
    if "module" in BOARDS[board]["label"]:
        return "ESP32 modules on your own board"
    return "ESP32 boards" if "esp32" in board else "Other"


def catalog() -> dict:
    """What the page needs to start a project: boards, their templates, default parts."""
    from .model import catalog as model_catalog
    models = [{"name": m["name"], "bus": m["bus"], "inputs": m["inputs"]} for m in model_catalog(proof=False)]
    from .hwcatalog import board_data, modules
    from . import expanders
    return {"t": "catalog", "models": models, "boards": [{"id": k, "label": b["label"], "family": family(k), "watch": b["watch"],
                                        "template": (TEMPLATES / f"{b.get('template', k)}.cpp").read_text(),
                                        "try": starter_try(b.get("template", k)), "hw": board_data(b["verino"])} for k, b in BOARDS.items()],
            "modules": modules(), "parts": DEFAULT_PARTS,
            "expanders": {"pins": expanders.PINS, "types": {"pca9685": list(expanders.PWM)}, "default_types": list(expanders.DIGITAL),
                          "int": list(expanders.INT_LINE)},   # simora/expanders.py: parts on their pins (on: "io.GPA0")
            "examples": [{"id": e["id"], "label": e["label"], "group": e["group"], "about": e["about"], "boards": e["boards"], "parts": e["parts"], "try": e["try"],
                          "app": (EXAMPLES / e["file"]).read_text(),
                          "web": {k: (EXAMPLES / v).read_text() for k, v in e.get("web", {}).items()}} for e in EXAMPLE_LIST]}


# Pins the assistant may use per board (from the boards' pinouts; the page traces the watch pins).
BOARD_PINS = {
    "esp32c3": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "free_gpio": [0, 1, 2, 3, 6, 7, 8, 10], "boot_button": 9,
                "rgb_led_ws2812": 8, "avoid": "GPIO12-17 flash, GPIO18/19 USB, GPIO20/21 UART0"},
    "esp32": {"i2c": "I2C0 SDA GPIO21, SCL GPIO22", "free_gpio": [2, 4, 5, 13, 14, 15, 16, 17, 18, 19, 23, 25, 26, 27, 32, 33],
              "boot_button": 0, "dac": [25, 26], "adc1": [32, 33, 34, 35, 36, 39], "avoid": "GPIO6-11 flash, GPIO1/3 UART0"},
    "esp32s3": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "rgb_led_ws2812": 38, "boot_button": 0,
                "free_pins": "leave a part's pin out: wire() picks one",
                "avoid": "GPIO26-32 flash, GPIO33-37 octal PSRAM, GPIO43/44 UART0, GPIO19/20 USB"},
    "esp32c5": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "rgb_led_ws2812": 27, "boot_button": 28,
                "free_pins": "leave a part's pin out: wire() picks one", "adc": "GPIO1..GPIO6",
                "avoid": "GPIO13/14 USB, GPIO11/12 UART0, GPIO15-22 flash and PSRAM",
                "not_simulated": "HX711, 74HC165; one serial service, on UART1"},
    "esp32c6": {"i2c": "I2C0 SDA GPIO6, SCL GPIO7", "rgb_led_ws2812": 8, "boot_button": 9,
                "free_pins": "leave a part's pin out: wire() picks one", "adc": "GPIO0..GPIO6",
                "avoid": "GPIO12/13 USB, GPIO16/17 UART0, GPIO24-30 flash",
                "not_simulated": "HX711, 74HC165; one serial service, on UART1"},
    "nrf52840_dk": {"i2c": "I2C0 SDA P0.26 (Arduino D14), SCL P0.27 (D15)", "pin_id": "port * 32 + pin: P0.13 = 13, P1.01 = 33",
                    "user_led": "LED1..LED4 P0.13..P0.16, active low", "user_button": "BTN1, BTN2 P0.11, P0.12; BTN3, BTN4 P0.24, P0.25, active low",
                    "free_pins": "leave a part's pin out: wire() picks one", "adc": "P0.03, P0.04, P0.28..P0.31 (A0..A5)",
                    "avoid": "P0.05-P0.08 console, P0.17 and P0.19-P0.23 flash, P0.18 reset, P0.00/P0.01 crystal",
                    "not_simulated": "vr::ble, vr::net without a W5500, vr::Can; one serial service, on UART1",
                    "note": "no WS2812 driver on nRF52"},
    "mimxrt1064_evk": {"i2c": "LPI2C1 SDA GPIO1_IO17 (Arduino D14), SCL GPIO1_IO16 (D15)",
                       "pin_id": "(port - 1) * 32 + bit: GPIO1_IO09 = 9, GPIO3_IO12 = 76, GPIO5_IO00 = 128",
                       "user_led": "USER_LED GPIO1_IO09 (D4), active low", "user_button": "SW8 GPIO5_IO00, active low",
                       "free_pins": "leave a part's pin out: wire() picks one", "adc": "A0..A5, D0, D1, D3, D6, D7",
                       "pwm": "D2..D5 and D10..D13; two outputs of one FlexPWM submodule share a frequency",
                       "avoid": "GPIO1_IO12/IO13 console; D5, D2 and D7 also go to the Ethernet PHY, the touch panel and the SD card switch",
                       "not_simulated": "vr::net without a W5500, vr::ble, vr::sleep"},
    "numaker_m032se": {"i2c": "I2C0 SDA PC0 (Arduino D14), SCL PC1 (D15)", "pin_id": "port * 16 + pin: PA0 = 0, PB14 = 30, PC4 = 36",
                       "user_led": "LEDR1 PB14, active low", "user_button": "none on the board: add a button part",
                       "free_pins": "leave a part's pin out: wire() picks one", "adc": "PB7, PB6, PB5, PB4, PB0, PB1 (A0..A5), PB3 (D1), PB2 (D0)",
                       "pwm": "PWM0 and PWM1: channels 0 and 1, 2 and 3, 4 and 5 of a unit share a frequency",
                       "avoid": "PB12/PB13 console, PF0/PF1 debugger, PF2..PF5 crystals",
                       "not_simulated": "vr::ble, vr::net without a W5500, vr::Can (the chip has none)",
                       "note": "16 KB of RAM and no FPU: small buffers, few tasks; no pull-down on any pin; sleep takes one of the four timers; no WS2812 driver"},
    "zero": {"i2c": "SERCOM3 SDA PA22, SCL PA23 (the SDA and SCL pins next to AREF)", "pin_id": "port * 32 + pin: PA17 = 17, PB8 = 40",
             "bus_number": "the SERCOM: I2C 3, SPI 4, UART 0; a SERCOM has one use, 5 is the console",
             "user_led": "L PA17 (D13), active high", "user_button": "none on the board: add a button part",
             "free_pins": "leave a part's pin out: wire() picks one", "adc": "PA2, PB8, PB9, PA4, PA5, PB2 (A0..A5)", "dac": "PA2 (A0)",
             "pwm": "TCC0 four channels, TCC1 and TCC2 two: one frequency for each unit",
             "interrupts": "16 lines, each shared by some pins (PA2, PA18, PB2); PA8 (D4) has none",
             "avoid": "PB22/PB23 console, PA30/PA31 debugger, PA24/PA25 USB, PA0/PA1 crystal",
             "not_simulated": "vr::ble, vr::net without a W5500, vr::Can (the chip has none), the chip's own USB port",
             "note": "32 KB of RAM and no FPU; no WS2812 driver"},
    "esp32c3-mini1": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "module": "bare module: no LED, no buttons; only its pads",
                      "free_pins": "leave a part's pin out: wire() picks one", "avoid": "GPIO20/21 UART0, strapping 2/8/9"},
    "esp32c3-wroom02": {"i2c": "I2C0 SDA GPIO4, SCL GPIO5", "module": "bare module: no LED, no buttons; only its pads",
                        "free_pins": "leave a part's pin out: wire() picks one", "avoid": "GPIO20/21 UART0, strapping 2/8/9"},
    "esp32s3-wroom1": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "module": "bare module: no LED, no buttons; only its pads",
                       "free_pins": "leave a part's pin out: wire() picks one",
                       "avoid": "GPIO35-37 octal PSRAM, GPIO43/44 UART0, strapping 0/3/45/46"},
    "esp32s3-wroom1-n8": {"i2c": "I2C0 SDA GPIO8, SCL GPIO9", "module": "bare module: no LED, no buttons; only its pads",
                          "free_pins": "leave a part's pin out: wire() picks one",
                          "avoid": "GPIO43/44 UART0, strapping 0/3/45/46 (IO35-37 are free: no octal PSRAM)"},
    "xiao_esp32s3": {"i2c": "I2C0 SDA GPIO5 (D4), SCL GPIO6 (D5)", "user_led": "USER_LED GPIO21, active low",
                     "free_pins": "leave a part's pin out: wire() picks one (only the D0..D12 pins)",
                     "avoid": "GPIO0 BOOT, GPIO19/20 USB; D6/D7 are UART0 (GPIO43/44)"},
    "nucleo_f411re": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_f446re": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_g071rb": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD4 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console (Arduino D0/D1 are PC5/PC4 here)"},
    "nucleo_c071rb": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD1 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console (Arduino D0/D1 are PB7/PB6 here); 24 KB of RAM"},
    "nucleo_l476rg": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_g474re": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console (Arduino D0/D1 are PC5/PC4 here); analog inputs only on A0, A1, A3, A4, A5"},
    "nucleo_l432kc": {"i2c": "I2C1 SDA PB7 (Arduino D4), SCL PB6 (D5)", "user_led": "LD3 PB3 (D13), active high",
                      "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2 console TX (also A7); D4/D5 may be bridged to A4/A5 by SB16/SB18; D7/D8 share the 32 kHz crystal"},
    "nucleo_f767zi": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD1 PB0, LD2 PB7, LD3 PB14, active high",
                      "user_button": "B1 PC13", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PD8/PD9 ST-LINK console; PA7 (D11) and the other RMII pins go to the Ethernet PHY"},
    "nucleo_h743zi": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD1 PB0, LD2 PE1, LD3 PB14, active high",
                      "user_button": "B1 PC13, active high", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PD8/PD9 ST-LINK console; PA7 and the other RMII pins go to the Ethernet PHY; analog inputs only on A0, A1, A3"},
    "bluepill_f103c8": {"i2c": "I2C1 SDA PB7, SCL PB6", "user_led": "PC13, active low",
                        "free_pins": "leave a part's pin out: wire() picks one",
                        "avoid": "PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal; F1 remaps pins per peripheral"},
    "blackpill_f401cc": {"i2c": "I2C1 SDA PB7, SCL PB6", "user_led": "PC13, active low",
                         "free_pins": "leave a part's pin out: wire() picks one",
                         "avoid": "PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal"},
    "blackpill": {"i2c": "I2C1 SDA PB7 (23), SCL PB6 (22)", "user_led": "PC13 (45), active low",
                  "key_button": "PA0 (0)", "free_pins": "leave a part's pin out: wire() picks one (PA9/PA10 console, PA11/PA12 USB, PC14/PC15 crystal are taken)",
                  "note": "no WS2812 driver on STM32"},
}
