# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Example projects of the workbench, and what to try with each (checks/web_page.py hints does every one of them).

A hint: `text` for the user, `do` the page's own messages to the session (or a wait in ms), `see` the proof that it worked: a pattern in the
serial output, in the event list or in the device's page. Numbers in the texts follow from the project's code."""

ALL = ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "nrf52840_dk", "mimxrt1064_evk", "numaker_m032se", "zero", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8",
       "xiao_esp32s3", "nucleo_f411re", "nucleo_f446re", "nucleo_g071rb", "nucleo_c071rb", "nucleo_l476rg", "nucleo_g474re", "nucleo_l432kc", "nucleo_f767zi", "nucleo_h743zi",
       "bluepill_f103c8", "blackpill_f401cc", "blackpill"]
WEB = [{"text": "Ask the device for GET /status: it answers with a count of its requests.", "dock": "net",
        "do": [{"t": "http", "method": "GET", "path": "/status", "body": ""}], "see": {"event": "HTTP 200 ← /status: device ok"}},
       {"text": "Switch the LED over HTTP: POST /led with the word on.", "dock": "net",
        "do": [{"t": "http", "method": "POST", "path": "/led", "body": "on"}], "see": {"event": "HTTP 200 ← /led: led on"}}]
DASH = [{"text": "Turn the pot to 80 %: the device's page follows, about 2640 mV.", "dock": "page",
         "do": [{"t": "part", "name": "pot", "value": 0.8}], "see": {"page": r"26[34]\d\s*mV"}}]
MQTT = [{"text": "Publish on to the topic lamp/set: the device switches its lamp.", "dock": "net",
         "do": [{"t": "mqtt", "topic": "lamp/set", "payload": "on"}], "see": {"serial": "lamp/set on -> lamp on"}}]


def starter_try(template: str) -> list:
    """What to try with a board's starter project (simora/web/templates)."""
    def warm(t, effect, more=""):
        return {"text": f"Warm the sensor to {t} °C: {effect}", "do": [{"t": "set", "part": "env", "input": "temperature_c", "value": t}],
                "see": {"serial": rf"T {t}\.0 C{more}"}}

    def press(name, send):
        return {"text": f"Press {name}: the display turns to its second page.", "do": send, "see": {"serial": "button: page 1"}}

    def part(name):
        return [{"t": "part", "name": name, "value": 1}, {"wait": 300}, {"t": "part", "name": name, "value": 0}]
    if template in ("esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6"):
        fan = (30 - 22) * 8   # the template's line: 8 % for each degree above 22
        boot = [{"t": "drive", "pin": "GPIO0", "level": 0}, {"wait": 300}, {"t": "drive", "pin": "GPIO0", "level": 1}] if template == "esp32s3" else part("boot")
        return [warm(30, f"the LED bar turns red and the fan speeds up to {fan} %.", f".*fan {fan} %"), press("BOOT", boot)]
    if template in ("blackpill", "nrf52840_dk", "mimxrt1064_evk"):
        name = {"blackpill": "key", "nrf52840_dk": "btn1", "mimxrt1064_evk": "sw8"}[template]
        return [warm(30, "above 28 °C the board's LED comes on."), press(name.upper(), part(name))]
    return [warm(30, "the display and the serial output follow within a second.")]


EXAMPLE_LIST = [
    {"id": "blink_knob", "label": "Blink with a knob", "file": "blink_knob.cpp", "group": "First steps",
     "about": "A lamp blinks; a knob sets the pace. Output, analog input, timing.",
     "parts": [{"name": "lamp", "type": "led"}, {"name": "knob", "type": "pot"}], "boards": ALL,
     "try": [{"text": "Turn the knob to zero: one blink then takes 100 ms.", "do": [{"t": "part", "name": "knob", "value": 0}],
              "see": {"serial": "one blink takes 100 ms"}}]},
    {"id": "button_lamp", "label": "Button and lamp", "file": "button_lamp.cpp", "group": "First steps",
     "about": "Each press switches the lamp, with the contact bounce of a real button filtered out.",
     "parts": [{"name": "lamp", "type": "led"}, {"name": "button", "type": "button"}], "boards": ALL,
     "try": [{"text": "Press the button with 5 ms of contact bounce: the lamp still switches once.",
              "do": [{"t": "part", "name": "button", "value": 1, "input": "bounce:5"}, {"wait": 300}, {"t": "part", "name": "button", "value": 0}],
              "see": {"serial": "lamp on"}}]},
    {"id": "servo_knob", "label": "Servo follows a knob", "file": "servo_knob.cpp", "group": "First steps",
     "about": "A hobby servo turns with a knob. PWM with a pulse in microseconds.",
     "parts": [{"name": "arm", "type": "servo"}, {"name": "knob", "type": "pot"}], "boards": ALL,
     "try": [{"text": "Turn the knob to zero: the arm goes to -90 degrees.", "do": [{"t": "part", "name": "knob", "value": 0}],
              "see": {"serial": "pulse 1000 us, angle -90"}}]},
    {"id": "two_tasks", "label": "Two tasks", "file": "two_tasks.cpp", "group": "First steps",
     "about": "A lamp keeps its pace while the app is busy. FreeRTOS tasks and a queue from an interrupt.",
     "parts": [{"name": "lamp", "type": "led"}, {"name": "button", "type": "button"}], "boards": ALL,
     "try": [{"text": "Press the button: the app works for 500 ms and the lamp still toggles every 100 ms.",
              "do": [{"t": "part", "name": "button", "value": 1}, {"wait": 300}, {"t": "part", "name": "button", "value": 0}],
              "see": {"serial": "job 1 done, the lamp toggled [456] times"}}]},
    {"id": "thermostat", "label": "Thermostat with a display", "file": "thermostat.cpp", "group": "Sensors and displays",
     "about": "Holds a room between 20 and 21 °C with a relay and shows it on an OLED. Heater off when the sensor fails.",
     "parts": [{"name": "room", "model": "sht3x", "address": 0x44}, {"name": "oled", "model": "ssd1306", "address": 0x3C}, {"name": "heater", "type": "relay"}], "boards": ALL,
     "try": [{"text": "Cool the room to 18 °C: the heater relay closes.", "do": [{"t": "set", "part": "room", "input": "temperature_c", "value": 18}],
              "see": {"serial": r"room 18\.0 C, heater on"}},
             {"text": "Warm it to 22 °C: the relay opens again.", "do": [{"t": "set", "part": "room", "input": "temperature_c", "value": 22}],
              "see": {"serial": r"room 22\.0 C, heater off"}},
             {"text": "Unplug the room sensor for three seconds: no reading, no heat.",
              "do": [{"t": "fault", "part": "room", "mode": "unplugged"}, {"wait": 3000}, {"t": "fault", "part": "room", "mode": "none"}],
              "see": {"serial": "SHT3x read failed, heater off"}}]},
    {"id": "data_logger", "label": "Data logger", "file": "data_logger.cpp", "group": "Sensors and displays",
     "about": "Keeps the last 10 minutes of a BME280 in RAM; a button prints minimum, maximum and average.",
     "parts": [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "report", "type": "button"}], "boards": ALL,
     "try": [{"text": "Warm the sensor to 31 °C for two seconds, then press report: the maximum is 31.0.",
              "do": [{"t": "set", "part": "env", "input": "temperature_c", "value": 31}, {"wait": 2200}, {"t": "part", "name": "report", "value": 1},
                     {"wait": 300}, {"t": "part", "name": "report", "value": 0}], "see": {"serial": r"readings, min .* max 31\.0 C"}}]},
    {"id": "battery_logger", "label": "Runs on a battery", "file": "battery_logger.cpp", "group": "Sensors and displays",
     "about": "Measures every 5 s and sleeps in between; a button wakes it and shows the value. The Battery tab says how long it lasts.",
     "parts": [{"name": "env", "model": "bme280", "address": 0x76}, {"name": "oled", "model": "ssd1306", "address": 0x3C}, {"name": "show", "type": "button"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3", "blackpill", "blackpill_f401cc",
                "nucleo_f411re", "nucleo_f446re", "nucleo_g071rb", "nucleo_c071rb", "nucleo_l476rg", "nucleo_g474re", "nucleo_l432kc", "bluepill_f103c8", "nrf52840_dk", "numaker_m032se", "zero"],
     "try": [{"text": "Press the button: the device wakes and shows the temperature for 3 s. The Battery tab shows what the display costs.", "dock": "battery",
              "do": [{"t": "part", "name": "show", "value": 1}, {"wait": 300}, {"t": "part", "name": "show", "value": 0}], "see": {"serial": "showing .* C for 3 s"}}]},
    {"id": "keeps_count", "label": "Keeps its count", "file": "keeps_count.cpp", "group": "Sensors and displays",
     "about": "Counts pulses in RAM and writes the count to flash only when the supply falls. The voltage detector warns in time.",
     "parts": [{"name": "load", "type": "led"}, {"name": "pulse", "type": "button"}],
     "boards": [b for b in ALL if b not in ("esp32c5", "esp32c6", "mimxrt1064_evk", "nucleo_c071rb")],   # no detector, or none that vr::power knows
     "try": [{"text": "Press twice, let the supply over the board fall to 2.3 V and take the power away: the count is still there.",
              "do": [{"t": "part", "name": "pulse", "value": 1}, {"wait": 200}, {"t": "part", "name": "pulse", "value": 0}, {"wait": 200},
                     {"t": "part", "name": "pulse", "value": 1}, {"wait": 200}, {"t": "part", "name": "pulse", "value": 0}, {"wait": 200},
                     {"t": "supply", "volts": 2.3}, {"wait": 500}, {"t": "supply", "volts": 3.3}, {"t": "power"}],
              "see": {"serial": "meter starts with 2 pulses"}}]},
    {"id": "motion_light", "label": "Motion light", "file": "motion_light.cpp", "group": "Sensors and displays",
     "about": "Switches a lamp on when something moves in the dark, and off 5 s later.",
     "parts": [{"name": "motion", "type": "pir"}, {"name": "light", "type": "ldr"}, {"name": "lamp", "type": "led"}], "boards": ALL,
     "try": [{"text": "Make it dark (5 lux) and walk past the sensor: the lamp comes on for 5 s.",
              "do": [{"t": "part", "name": "light", "value": 5}, {"wait": 800}, {"t": "part", "name": "motion", "value": 1}, {"wait": 500},
                     {"t": "part", "name": "motion", "value": 0}], "see": {"serial": "motion in the dark: lamp on"}}]},
    {"id": "http_client", "label": "HTTP client (ESP)", "file": "http_client.cpp", "group": "Networking",
     "about": "The device asks a server every 2 s and does what the answer says.",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": [{"text": "Let the server answer \"on\" to the device's question: the lamp lights.", "dock": "net",
              "do": [{"t": "http_route", "method": "GET", "path": "/api/led", "status": 200, "body": "on"}], "see": {"serial": "HTTP /api/led: on"}}]},
    {"id": "ota_update", "label": "Update over the air (ESP)", "file": "ota_update.cpp", "group": "Networking",
     "about": "The device fetches a new firmware, checks it, and goes back to the old one when it does not work.",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": [{"text": "Offer version 2 and cut the power in the middle of the download: version 1 starts again and fetches it once more.", "dock": "net",
              "do": [{"t": "offer_update", "edit": ["VERSION = 1", "VERSION = 2"], "interrupt": "power"}],
              "see": {"serial": "version 2 works and stays", "within": 300}}]},
    {"id": "web_server_wifi", "label": "Web server (ESP)", "file": "web_server_wifi.cpp", "group": "Networking",
     "about": "The device is the server: read its state and switch its LED over HTTP.",
     "parts": [{"name": "led", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": WEB},
    {"id": "dashboard_esp", "label": "Live dashboard, WebSocket (ESP)", "file": "dashboard_esp.cpp", "group": "Networking",
     "about": "A web page on the device with live values, pushed over WebSocket.", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": DASH},
    {"id": "dashboard_w5500", "label": "Live dashboard, WebSocket (W5500)", "file": "dashboard_w5500.cpp", "group": "Networking",
     "about": "The same live page over a W5500 Ethernet chip, for boards without Wi-Fi.", "web": {"web/index.html": "dashboard.html"},
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}, {"name": "pot", "type": "pot"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_g474re", "nucleo_c071rb", "nucleo_f767zi", "nucleo_h743zi", "bluepill_f103c8",
                "mimxrt1064_evk", "numaker_m032se", "zero"],
     "try": DASH},
    {"id": "web_server_w5500", "label": "Web server (W5500)", "file": "web_server_w5500.cpp", "group": "Networking",
     "about": "An HTTP server over a W5500 Ethernet chip, for boards without Wi-Fi.",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "led", "type": "led"}],
     "boards": ["blackpill", "nucleo_f411re", "nucleo_l476rg", "nucleo_g474re", "nucleo_c071rb", "nucleo_f767zi", "nucleo_h743zi", "bluepill_f103c8", "esp32c3", "esp32", "esp32c5", "esp32c6",
                "nrf52840_dk", "mimxrt1064_evk", "numaker_m032se", "zero"],
     "try": WEB},
    {"id": "ble_uart", "label": "BLE UART (ESP)", "file": "ble_uart.cpp", "group": "Networking",
     "about": "A serial line to a phone over Bluetooth LE.", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": [{"text": "Be the phone: connect and send \"hello\". The device logs it and sends it back.", "dock": "net",
              "do": [{"t": "ble", "action": "connect"}, {"wait": 1500}, {"t": "ble", "action": "write", "data": "hello\n"}],
              "see": {"serial": "BLE got hello"}}]},
    {"id": "wifi_mqtt", "label": "Wi-Fi MQTT (ESP)", "file": "wifi_mqtt.cpp", "group": "Networking",
     "about": "Reports to an MQTT broker and takes commands from it.",
     "parts": [{"name": "lamp", "type": "led"}],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3"],
     "try": MQTT},
    {"id": "w5500_mqtt", "label": "Ethernet MQTT (W5500)", "file": "w5500_mqtt.cpp", "group": "Networking",
     "about": "MQTT over a W5500 Ethernet chip, for every board here.",
     "parts": [{"name": "eth", "model": "w5500"}, {"name": "lamp", "type": "led"}],
     "boards": ["blackpill", "esp32c3", "esp32", "esp32c5", "esp32c6", "esp32s3", "esp32c3-mini1", "esp32c3-wroom02", "esp32s3-wroom1", "esp32s3-wroom1-n8", "xiao_esp32s3",
                "nucleo_f411re", "nucleo_f446re", "nucleo_g071rb", "nucleo_c071rb", "nucleo_l476rg", "nucleo_g474re", "nucleo_l432kc", "nucleo_f767zi", "nucleo_h743zi", "bluepill_f103c8",
                "blackpill_f401cc", "nrf52840_dk", "mimxrt1064_evk", "numaker_m032se", "zero"],
     "try": MQTT},
    {"id": "can_node", "label": "CAN node", "file": "can_node.cpp", "group": "Fieldbus",
     "about": "Sends a counter on a CAN bus and answers setpoints.", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6", "nucleo_f446re", "nucleo_l476rg", "bluepill_f103c8", "nucleo_f767zi", "nucleo_h743zi", "nucleo_g474re", "mimxrt1064_evk"],
     "try": [{"text": "Be another node: send the setpoint 42 (frame 0x200, data 2a). The device logs it and answers with 0x201.", "dock": "net",
              "do": [{"t": "can", "frame": {"id": 0x200, "data": [42], "ext": False}}], "see": {"serial": "CAN setpoint 42"}}]},
    {"id": "modbus_meter", "label": "Modbus RTU energy meter (RS-485)", "file": "modbus_meter.cpp", "group": "Fieldbus",
     "about": "Reads an energy meter over RS-485 and switches an alarm above 240 V.", "parts": [],
     "boards": ["esp32c3", "esp32", "esp32c5", "esp32c6", "blackpill", "nucleo_l476rg", "nucleo_g071rb", "bluepill_f103c8", "nrf52840_dk", "mimxrt1064_evk", "numaker_m032se", "zero", "nucleo_f767zi", "nucleo_h743zi", "nucleo_g474re"],
     "try": [{"text": "Raise the meter to 245.5 V, above the 240 V limit: the device switches the alarm relay.", "dock": "net",
              "do": [{"t": "modbus", "device": "meter", "table": "input", "start": 0, "values": [2455]}], "see": {"serial": "MB alarm on"}}]},
]
