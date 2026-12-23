# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Boards, example projects and the pins of each board: what the page and the assistant start from."""
from pathlib import Path




TEMPLATES = Path(__file__).parent / "web" / "templates"
EXAMPLES = Path(__file__).parent / "web" / "examples"


# Example projects: code and parts that run on the listed boards (the pin solver wires them per board).
EXAMPLE_LIST = [
    {"id": "http_client", "label": "HTTP client (ESP)", "file": "http_client.cpp",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "web_server_wifi", "label": "Web server (ESP)", "file": "web_server_wifi.cpp",
     "parts": [{"name": "led", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "dashboard_esp", "label": "Live dashboard, WebSocket (ESP)", "file": "dashboard_esp.cpp", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "dashboard_w5500", "label": "Live dashboard, WebSocket (W5500)", "file": "dashboard_w5500.cpp", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_f767zi", "bluepill_f103c8"]},
    {"id": "web_server_w5500", "label": "Web server (W5500)", "file": "web_server_w5500.cpp",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_f767zi", "bluepill_f103c8", "esp32c3", "esp32", "esp32c6",
                "nrf52840_dk"]},
    {"id": "ble_uart", "label": "BLE UART (ESP)", "file": "ble_uart.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "wifi_mqtt", "label": "Wi-Fi MQTT (ESP)", "file": "wifi_mqtt.cpp",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"]},
    {"id": "w5500_mqtt", "label": "Ethernet MQTT (W5500)", "file": "w5500_mqtt.cpp",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "lamp", "type": "led"}],
     "boards": ["blackpill", "esp32c3", "esp32", "esp32c6", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3",
                "nucleo_f411re", "nucleo_f446re", "nucleo_g071rb", "nucleo_l476rg", "nucleo_l432kc", "nucleo_f767zi", "bluepill_f103c8",
                "blackpill_f401cc", "nrf52840_dk"]},
    {"id": "can_node", "label": "CAN node", "file": "can_node.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "nucleo_f446re", "nucleo_l476rg", "bluepill_f103c8"]},
    {"id": "modbus_meter", "label": "Modbus RTU energy meter (RS-485)", "file": "modbus_meter.cpp", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32c6", "blackpill", "nucleo_l476rg", "nucleo_g071rb", "bluepill_f103c8", "nrf52840_dk"]},
]


# The boards of the first release (docs/history/phase-3.md): build env of simora/buildbase, simulated board, I2C bus
# name the parts use, and the pins the page traces and offers as buttons.
BOARDS = {
    "esp32c3": {"label": "ESP32-C3 DevKitM", "env": "esp32c3", "board": {"engine": "qemu", "machine": "esp32c3"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c3-devkitm-1", "i2c_pins": ("GPIO4", "GPIO5")},
    "esp32": {"label": "ESP32 DevKit", "env": "esp32", "board": {"engine": "qemu", "machine": "esp32"},
              "i2c": "i2c0", "watch": ["GPIO0", "GPIO18", "GPIO25"], "verino": "esp32dev", "i2c_pins": ("GPIO21", "GPIO22")},
    "esp32s3": {"label": "ESP32-S3 DevKitC-1", "env": "esp32s3", "board": {"engine": "qemu", "machine": "esp32s3"},
                "i2c": "i2c0", "watch": ["GPIO0", "GPIO38"], "verino": "esp32-s3-devkitc-1", "i2c_pins": ("GPIO8", "GPIO9")},
    "esp32c6": {"label": "ESP32-C6 DevKitC-1", "env": "esp32c6", "board": {"engine": "esp-emu", "machine": "esp32c6"},
                "i2c": "i2c0", "watch": ["GPIO3", "GPIO8", "GPIO9"], "verino": "esp32-c6-devkitc-1", "i2c_pins": ("GPIO6", "GPIO7")},
    "nrf52840_dk": {"label": "nRF52840 DK", "env": "nrf52840_dk",
                    "board": {"engine": "renode", "platform": "platforms/cpus/nrf52840.repl", "uart": "uart0",
                              "systick_hz": 64_000_000},
                    "i2c": "i2c0", "watch": ["P0.11", "P0.13"], "verino": "nrf52840_dk", "i2c_pins": ("P0.26", "P0.27")},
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
                      "board": {"engine": "renode", "platform": "stm32:STM32F411RE", "uart": "usart2", "systick_hz": 100_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f411re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_f446re": {"label": "Nucleo-F446RE", "env": "nucleo_f446re",
                      "board": {"engine": "renode", "platform": "stm32:STM32F446RE", "uart": "usart2", "systick_hz": 100_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f446re", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_g071rb": {"label": "Nucleo-G071RB", "env": "nucleo_g071rb",
                      "board": {"engine": "renode", "platform": "stm32:STM32G071RB", "uart": "usart2", "systick_hz": 64_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_g071rb", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l476rg": {"label": "Nucleo-L476RG", "env": "nucleo_l476rg",
                      "board": {"engine": "renode", "platform": "stm32:STM32L476RG", "uart": "usart2", "systick_hz": 80_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l476rg", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "nucleo_l432kc": {"label": "Nucleo-L432KC (Nucleo-32)", "env": "nucleo_l432kc",
                      "board": {"engine": "renode", "platform": "stm32:STM32L432KC", "uart": "usart2", "systick_hz": 80_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_l432kc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "nucleo_f767zi": {"label": "Nucleo-F767ZI (Nucleo-144)", "env": "nucleo_f767zi",
                      "board": {"engine": "renode", "platform": "simora:stm32f767.repl", "uart": "usart3",
                                "systick_hz": 216_000_000},
                      "i2c": "i2c1", "watch": [], "verino": "nucleo_f767zi", "i2c_pins": ("PB9", "PB8"), "template": "stm32"},
    "bluepill_f103c8": {"label": "Blue Pill F103C8", "env": "bluepill_f103c8",
                        "board": {"engine": "renode", "platform": "stm32:STM32F103C8", "uart": "usart1", "systick_hz": 72_000_000},
                        "i2c": "i2c1", "watch": [], "verino": "bluepill_f103c8", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill_f401cc": {"label": "BlackPill F401CC", "env": "blackpill_f401cc",
                         "board": {"engine": "renode", "platform": "stm32:STM32F401CC", "uart": "usart1", "systick_hz": 84_000_000},
                         "i2c": "i2c1", "watch": [], "verino": "blackpill_f401cc", "i2c_pins": ("PB7", "PB6"), "template": "stm32"},
    "blackpill": {"label": "BlackPill F411", "env": "blackpill",
                  "board": {"engine": "renode", "platform": "stm32:STM32F411CE", "uart": "usart1",
                            "systick_hz": 100_000_000},   # Verino runs the F411 at 100 MHz
                  "i2c": "i2c1", "watch": ["PA0", "PC13"], "verino": "blackpill_f411ce", "i2c_pins": ("PB7", "PB6")},
}
DEFAULT_PARTS = [{"name": "env", "model": "bme280", "address": 0x76, "set": {"temperature_c": 23.4, "humidity_pct": 48}},
                 {"name": "oled", "model": "ssd1306", "address": 0x3C}]


def catalog() -> dict:
    """What the page needs to start a project: boards, their templates, default parts."""
    from .model import catalog as model_catalog
    models = [{"name": m["name"], "bus": m["bus"], "inputs": m["inputs"]} for m in model_catalog()]
    from .hwcatalog import board_data, modules
    from . import expanders
    return {"t": "catalog", "models": models, "boards": [{"id": k, "label": b["label"], "watch": b["watch"],
                                        "template": (TEMPLATES / f"{b.get('template', k)}.cpp").read_text(),
                                        "hw": board_data(b["verino"])} for k, b in BOARDS.items()],
            "modules": modules(), "parts": DEFAULT_PARTS,
            "expanders": {"pins": expanders.PINS, "types": {"pca9685": list(expanders.PWM)}, "default_types": list(expanders.DIGITAL),
                          "int": list(expanders.INT_LINE)},   # simora/expanders.py: parts on their pins (on: "io.GPA0")
            "examples": [{"id": e["id"], "label": e["label"], "boards": e["boards"], "parts": e["parts"],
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
    "esp32c6": {"i2c": "I2C0 SDA GPIO6, SCL GPIO7", "rgb_led_ws2812": 8, "boot_button": 9,
                "free_pins": "leave a part's pin out: wire() picks one", "adc": "GPIO0..GPIO6",
                "avoid": "GPIO12/13 USB, GPIO16/17 UART0, GPIO24-30 flash",
                "not_simulated": "vr::net without a W5500, vr::ble, vr::Can, HX711, 74HC165; one serial service, on UART1"},
    "nrf52840_dk": {"i2c": "I2C0 SDA P0.26 (Arduino D14), SCL P0.27 (D15)", "pin_id": "port * 32 + pin: P0.13 = 13, P1.01 = 33",
                    "user_led": "LED1..LED4 P0.13..P0.16, active low", "user_button": "BTN1, BTN2 P0.11, P0.12; BTN3, BTN4 P0.24, P0.25, active low",
                    "free_pins": "leave a part's pin out: wire() picks one", "adc": "P0.03, P0.04, P0.28..P0.31 (A0..A5)",
                    "avoid": "P0.05-P0.08 console, P0.17 and P0.19-P0.23 flash, P0.18 reset, P0.00/P0.01 crystal",
                    "not_simulated": "vr::ble, vr::net without a W5500, vr::Can, vr::Counter, vr::Encoder, vr::AnalogStream; one serial service, on UART1",
                    "note": "no WS2812 driver on nRF52"},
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
    "nucleo_l476rg": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD2 PA5, active high",
                      "user_button": "B1 PC13, active low", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2/PA3 ST-LINK console"},
    "nucleo_l432kc": {"i2c": "I2C1 SDA PB7 (Arduino D4), SCL PB6 (D5)", "user_led": "LD3 PB3 (D13), active high",
                      "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PA2 console TX (also A7); D4/D5 may be bridged to A4/A5 by SB16/SB18; D7/D8 share the 32 kHz crystal"},
    "nucleo_f767zi": {"i2c": "I2C1 SDA PB9 (Arduino D14), SCL PB8 (D15)", "user_led": "LD1 PB0, LD2 PB7, LD3 PB14, active high",
                      "user_button": "B1 PC13", "free_pins": "leave a part's pin out: wire() picks one",
                      "avoid": "PD8/PD9 ST-LINK console; PA7 (D11) and the other RMII pins go to the Ethernet PHY"},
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
