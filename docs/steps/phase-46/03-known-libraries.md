# Phase 46 / 03 — Well-known libraries, unchanged

**Why:** what counts is that the firmware people already have runs right.

**To do** (simora): the most used Arduino and ESP-IDF libraries for the 52 parts that Simora has, unchanged, on an ESP32-C3 and a Black Pill; a table of what runs. Licences: fetched by PlatformIO for a test, nothing copied; permissive ones only.

Split into:
- **03a — Arduino, I2C** : spikes/libraries, checks/libraries.py, docs/libraries.md; the faults of the models.
- **03b — what 03a left to the engines**: a transfer on an STM32's I2C takes its time; a byte that a part refuses (the reset command of a MAX17048); the reserved addresses up to 7Fh on QEMU (a patch, a new archive).
- **03c — Arduino, SPI and pins**: displays, card, radio, thermocouples, RFID, touch; DHT, DS18B20, HX711, HC-SR04, WS2812.
- **03d — Arduino, serial lines and network**: GPS (Adafruit GPS), Modbus (ModbusMaster), MQTT (PubSubClient, 256dpi), ArduinoJson, W5500 (the core's ETH class). Not: TinyGPSPlus,
  TinyGSM, ArduinoMqttClient, NeoPixel, TM1637, Arduino's Ethernet (LGPL or GPL in them).
- **03e — an input that nobody drives follows its pull resistor**: found by Bounce2 in 03d. Such a pin reads 0 on QEMU and Renode, so a button with `INPUT_PULLUP` looks pressed until the scenario drives it.
  ESP32, S3, C3 (IO_MUX, a patch), STM32 (PUPDR; F1 CNF and ODR), nRF52840 (PIN_CNF), Nuvoton (PUSEL, quasi-bidirectional), i.MX RT (pad control). A level that a scenario or a part puts there wins.
  Then Bounce2 and Encoder in spikes/libraries; the workbench and `simora init` beside it.
- **03f — ESP-IDF components** of Espressif's registry, as far as the network lets them in.

**Done when:** the table is in docs/, each row from a run with its twin; each fault found is mended or in docs/limits.md.
