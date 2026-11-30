# Stage reports 2026-11

Append-only, newest last (tools/report.py).

## 2026-11-29 22:50 · Board data with header pins and on-board parts

Plan: S3-04b step 1  
Note: chipdata/boards gains header rows, labels and on-board LED/button/WS2812 with sources; tools/boards.py checks them. DevKitM-1, DevKitC V4 (Espressif), XIAO ESP32C3 (labels only), BlackPill (stm32-base.org). NodeMCU-32S and C3 SuperMini wait for a source and stay out of the UI.  
Checks: verino pytest 144, design_check 0 fail  
Commits:
- simora 9fe8ae1 docs(plan): S3-04b board and module catalog
- simora 8b02e18 docs(plan): S3-04b step 1 progress
- verino ad653c3 feat(chipdata): board header pins, labels and on-board parts

## 2026-11-29 23:00 · Breakout module catalog

Plan: S3-04b step 2  
Note: chipdata/modules + tools/modules.py; 8 Adafruit modules (BME280, OLED 128x64, DS3231, ADS1115, BH1750, INA219, SHT31-D, AHT20) with jumper addresses; simora/hwcatalog.py keeps modules Simora simulates and offers a generic breakout per model.  
Checks: verino pytest 157, simora 215  
Commits:
- simora 8ea9145 feat(app): board and module catalog from Verino chipdata
- verino d24ad85 feat(chipdata): breakout module catalog

## 2026-11-29 23:40 · Simple GPIO parts

Plan: S3-04b step 3  
Note: LED, relay, buzzer, servo (SG90 1-2 ms), button, PIR, pot, LDR divider; live part/part_input messages; Parts card. Fixed: steady level after a PWM summary was dropped. Open: C3 ADC reads 1.65 V as 1836 mV.  
Checks: simora pytest 226; C3 live run  
Commits:
- simora 23383dc feat(live): simple GPIO parts (LED, relay, buzzer, servo, button, PIR, pot, LDR)

## 2026-11-30 05:00 · Pickers, auto-wiring, pins.h and wiring view

Plan: S3-04b step 4  
Note: Module/part pickers; Verino pin solver picks pins on ESP boards; include/pins.h generated per build; assistant tools list_modules, wire, part_input; Board|Wiring view drawn from server-decided wires. BlackPill pins by hand (no STM32 solver).  
Checks: simora pytest 238; browser run on C3  
Commits:
- simora f68f18c feat(app): module and part pickers, auto-wiring and pins.h
- simora e2a87d3 feat(app): wiring view of the board and its parts

## 2026-11-30 05:20 · MPU-6050 driver and model

Plan: S3-04b step 5  
Note: Driver from RM-MPU-6000A-00 (native test + mutation check), model with sleep/ranges/saturation; spike passes on ESP32, C3, BlackPill, twins fail. examples/basic esp32dev 152459/13504, blackpill 12344/888 (Flash/RAM bytes).  
Checks: simora pytest 239; drivers native 99/101 (2 ssd1306 failures predate this)  
Commits:
- simora c048e48 feat(models): MPU-6050 model and spike
- verino-drivers 68916f9 feat(mpu6050): InvenSense MPU-6050 driver

## 2026-11-30 07:32 · DHT22/DHT11 on a single-wire pin bus

Plan: S3-04b step 5  
Note: QEMU GPIO plays the sensor frame in virtual time after the start signal (W command, patch 0002); models dht22/dht11; Verino dht driver; passes on ESP32 and C3, twins fail, short start stays silent; workbench wires it. Open: Renode (BlackPill). examples/basic esp32dev 136471/13208, blackpill 9176/624.  
Checks: simora pytest 242; drivers check ok  
Commits:
- simora 05ac2d4 feat(models): DHT22 and DHT11 on a single-wire pin bus
- verino-drivers ae6dc01 feat(dht): DHT22 (AM2302) and DHT11 driver

## 2026-11-30 07:47 · HC-SR04 and the C3 systimer fix

Plan: S3-04b step 5  
Note: Echo pulse after a trigger pulse (E command, patch 0002), model hcsr04, Verino driver hcsr04; passes on ESP32 and C3, twins fail; workbench wires trig+echo. Fixed QEMU C3 systimer losing a tick fraction per read (~2 % slow under polling). examples/basic esp32dev 135951/13200, blackpill 8832/636. Open: upstream report (needs approval), Renode pin sensors.  
Checks: simora pytest 245; sleep C3 scenarios pass; drivers check ok  
Commits:
- simora da28ea2 feat(models): HC-SR04 and the C3 systimer fraction fix
- verino-drivers 4973781 feat(hcsr04): HC-SR04 ultrasonic distance driver

## 2026-11-30 08:42 · LCD1602 on a PCF8574 backpack; upstream issue drafted

Plan: S3-04b step 5  
Note: Model lcd1602 (HD44780, 4-bit nibbles, ROM A00, backlight), display text/backlight expectations, live lcd messages and a 16x2 panel; Verino driver lcd1602 with native test + mutations; passes on ESP32, C3, BlackPill, twins fail. examples/basic esp32dev 151595/13504, blackpill 9548/888. espressif/qemu systimer issue drafted in docs/upstream (filing needs the maintainer's GitHub account).  
Checks: simora pytest 246; drivers native lcd1602 2/2; drivers check ok  
Commits:
- simora 63cbe55 docs(upstream): draft issue for the espressif/qemu systimer fraction
- simora 1a4a56d feat(models): LCD1602 (HD44780 on a PCF8574 backpack)
- verino-drivers 0d7829e feat(lcd1602): 16x2 HD44780 LCD on a PCF8574 backpack

## 2026-11-30 09:18 · BMP280

Plan: S3-04b step 5  
Note: Model bmp280 (BME280 without humidity, id 58h); Verino Bme280 driver accepts the BMP280 (humidity NAN, has_humidity()); passes on ESP32, C3, BlackPill, twins fail. DS18B20 needs an open-drain pin mode in Verino core and a 1-Wire slave in QEMU.  
Checks: simora pytest 247; drivers native bme280 6/6; drivers check ok  
Commits:
- simora e994165 feat(models): BMP280
- verino-drivers bf74f88 feat(bme280): also drive the BMP280

## 2026-11-30 09:38 · Strict models and board checks

Plan: S3-04c (1)-(4)  
Note: Strict datasheet timing by default (lenient: true to turn off); I2C events carry virtual time (QEMU + Renode bridges); BME/BMP280 conversion time and reset values, DHT returns the previous measurement, LCD drops early strobes (report timing_violations). Driver fixes: dht begin retry, mpu6050 logs wrong id. 5 V notes in the workbench. hwcheck.yaml for 5 spikes. Early-read twin fails strict, passes lenient. Left: strict timing for older models; board runs (A-12) by the maintainer.  
Checks: simora pytest 250; BME280 weather/arduino_bme280 BlackPill pass; DHT, LCD, BMP280 spikes pass, twins fail; drivers native mpu6050 4/4  
Commits:
- simora e3b3b51 docs(plan): S3-04c, the same driver on Simora and on the board
- simora bef5eb1 feat(models): strict datasheet timing, board checks for the new spikes
- verino-drivers 82a8761 fix(dht, mpu6050): behave on boards as in Simora's strict models

## 2026-11-30 10:40 · DS18B20 and vr::OpenDrain

Plan: S3-04b step 5  
Note: Verino core OpenDrain pin mode (change note 0011); DS18B20 1-Wire slave in the QEMU GPIO model with strict conversion time and slot checks; model + Verino driver; passes on ESP32 and C3, twins fail. Fixed: ESP32 dual-core vCPU slices stalled 1-Wire slots; fine 5 us slices only around time-critical pin activity. examples/basic esp32dev 136503/13208, blackpill 9300/628. Disk: 2 GB free on the workspace.  
Checks: verino native test_core 14/14, design_check 0 fail, pytest 157; simora pytest 251; DHT, sonar, DS18B20 spikes pass on ESP32 and C3  
Commits:
- simora 3a5fa9e feat(models): DS18B20 on a 1-Wire pin
- verino 7247e89 feat(core): vr::Pin OpenDrain mode
- verino-drivers 332f39f feat(ds18b20): DS18B20 1-Wire temperature driver

## 2026-11-30 10:54 · ST7789 and ILI9341 SPI TFTs

Plan: S3-04b step 5  
Note: D/C pin on SPI parts; DCS model with window, MADCTL, RGB565/18-bit, IPS inversion and BGR as module properties; live PNG frames and a TFT card; Verino tft driver; passes on ESP32 and C3, twins fail. examples/basic esp32dev 162531/14644, blackpill 10748/1352. Open: SPI time stamps, Renode TFT.  
Checks: simora pytest 253; drivers check ok; spi-tft ESP32 and C3 pass  
Commits:
- simora 2765bc2 feat(models): ST7789 and ILI9341 SPI TFTs
- verino-drivers c72ab89 feat(tft): ST7789 and ILI9341 SPI colour TFT driver

## 2026-11-30 11:23 · VL53L0X: Pololu driver + behavioural model

Plan: S3-04b step 5 (closed); S3-04d opened  
Note: Pololu vl53l0x-arduino vendored unchanged in verino-drivers vl53l0x (level sim) via the Verino Arduino layer; model vl53l0x is behavioural (tests the driver flow, not the chip); spike i2c-vl53l0x passes on ESP32, C3, BlackPill, twins fail. Found: spike loops spinning on vr::Every trip the ESP-IDF task watchdog after 5 s (S3-04d).  
Checks: pytest 254 passed; drivers.py check ok; pio run esp32/esp32c3/blackpill ok; 3 scenarios pass, 3 twins fail  
Commits:
- simora d427718 feat(models): VL53L0X behavioural model and i2c-vl53l0x spike
- verino-drivers 46c9360 feat(vl53l0x): VL53L0X time-of-flight driver (Pololu, unchanged)

## 2026-11-30 11:43 · ESP-IDF task watchdog vs. polling loops

Plan: S3-04d (part)  
Note: Verino 0012: VR_APP reconfigures the task watchdog without the app core's idle task; polling loops no longer print task_wdt; vr::watchdog unchanged. task_wdt forbidden in every spike hwcheck.yaml.  
Checks: verino pytest 157, native 133, design_check fail=0, weather builds; Simora mpu6050 + watchdog scenarios pass, twins fail  
Commits:
- simora d427718 feat(models): VL53L0X behavioural model and i2c-vl53l0x spike
- simora e97cdd7 test(spikes): forbid task_wdt in every hwcheck
- verino b260bb7 fix(espidf): stop watching the app core's idle task in the task watchdog

## 2026-11-30 12:06 · SPI time stamps and strict TFT waits

Plan: S3-04d (part)  
Note: QEMU SPI lines carry virtual time; st7789/ili9341 0.2.0 drop commands inside the reset and sleep-out waits when strict; spi-tft early twin fails strict, passes lenient. Verino hwcheck: a newer sim run replaces the old record.  
Checks: Simora pytest 255; Verino pytest 157; spi-tft 4 scenarios + 2 early runs as expected; drivers.py check ok  
Commits:
- simora e97cdd7 test(spikes): forbid task_wdt in every hwcheck
- simora f49926f feat(spi): QEMU SPI time stamps; strict TFT reset and sleep-out waits
- verino 7d32e5d fix(hwcheck): a newer sim run of the same scenario replaces its record
- verino-drivers b0207ec chore(tft): sim records against the strict st7789 model (0.2.0)

## 2026-11-30 13:03 · Renode pin sensors and TFT

Plan: S3-04d (partly: Renode TFT and single-wire sensors; STM32 pin solver left)  
Note: PinParts.cs plays DHT, HC-SR04 and DS18B20 on instruction-exact time and models the STM32 line level (release by input, open drain, OTYPER); SocketSPI time stamps. Found and fixed: Verino STM32 micros() inside NoIrq, DS18B20 reset/write-0 margins.  
Checks: pytest 255; BlackPill gpio-dht/sonar/ds18b20, spi-tft (+early) pass and twins fail; 15 other BlackPill spikes and stm32-sleep on 4 boards rebuilt and pass; ds18b20 and tft-early ESP scenarios as expected; Verino pytest 157, native 133, design_check ok=61; drivers check ok  
Commits:
- simora f49926f feat(spi): QEMU SPI time stamps; strict TFT reset and sleep-out waits
- simora e867e92 feat(renode): TFT and single-wire sensors on Renode (BlackPill)
- verino f30ff46 fix(stm32): keep micros() and the HAL tick right inside vr::NoIrq
- verino-drivers 94f7903 fix(ds18b20): keep the reset and write-0 lows above the datasheet minimum
- verino-drivers 325e4ff chore(drivers): sim records for BlackPill on Renode (dht, hcsr04, ds18b20, tft)

## 2026-11-30 13:21 · STM32 pin solver for auto pins on BlackPill

Plan: S3-04d done  
Note: Verino tools/pins_stm32.py (change note 0013) from the header, taken pins, console USART, AF table, Pwm::begin timer order, EXTI lines; the workbench uses it for every board.  
Checks: Simora pytest 258; Verino pytest 166, design_check ok=61; workbench end to end on Renode: LED/pot/DHT22 on auto pins PB2/PB1/PA4 work  
Commits:
- simora e867e92 feat(renode): TFT and single-wire sensors on Renode (BlackPill)
- simora 52e0930 feat(workbench): auto pins on BlackPill through Verino's STM32 solver
- verino c320e1e feat(pins): solve STM32 stand-alone boards (BlackPill)

## 2026-11-30 14:18 · ESP boards, modules and connectivity per chip

Plan: S3-04e (1, 3 partly; 2 waits; 4 proposal)  
Note: S3 DevKitC-1, C3-MINI-1, C3-WROOM-02, S3-WROOM-1 N8R8 in the workbench (pads only); BLE, ESP-NOW and MQTT now on C3 and S3; S31 has no QEMU machine or chip data yet; STM32 board proposal in the plan  
Checks: workbench end to end: S3 DevKitC-1, C3-MINI-1, S3-WROOM-1 build and run; ble_uart/espnow/net_mqtt C3+S3 pass, twins fail; Verino pytest 169, boards check 0 problems, design_check ok=61; Simora pytest 258  
Commits:
- simora d0be8e0 feat(workbench): ESP32-S3 DevKitC-1 and three bare ESP32 modules
- simora 0a2ce88 feat(ble): BLE scenarios on QEMU esp32c3 and esp32s3; plan S3-04e
- verino 28a46bc feat(boards): ESP32-C3-MINI-1, ESP32-C3-WROOM-02, ESP32-S3-WROOM-1 (N8R8) modules; S3 DevKitC-1 header
- verino cdd81da feat(examples): BLE, ESP-NOW and MQTT simulation builds for ESP32-C3 and ESP32-S3

## 2026-11-30 15:13 · W5500 example, STM32F767, four STM32 boards

Plan: S3-04e 3 and 4  
Note: W5500 Ethernet MQTT example in the workbench (SPI parts, session broker, publish from the page); STM32F767 stand-alone in Verino and on Renode; Nucleo-F411RE, Nucleo-L476RG, Blue Pill, BlackPill F401CC in the workbench; H743 out (no Renode RCC, new clock/DMA/ADC/SPI)  
Checks: workbench end to end: W5500 MQTT on BlackPill, C3, S3-WROOM-1, F411RE, Blue Pill; templates on the four new boards; F767 i2c-env/spi-thermo/net_mqtt pass and twins fail; Verino pytest 174, design_check ok=61, native 133, families build; Simora pytest 262  
Commits:
- simora 0a2ce88 feat(ble): BLE scenarios on QEMU esp32c3 and esp32s3; plan S3-04e
- simora dce8714 feat(workbench): W5500 Ethernet MQTT example, SPI parts and the session broker
- simora 1fd953c feat(stm32): STM32F767 on Renode, four more STM32 boards in the workbench
- verino f8f3ead feat(stm32): STM32F767 stand-alone (Nucleo-F767ZI)
- verino 1e31e03 feat(boards): Nucleo-F411RE, Nucleo-L476RG, Blue Pill F103C8, BlackPill F401CC; F1 remap groups in the solver

## 2026-11-30 15:37 · SNTP, link loss and OTA on C3/S3; C3 cache fix

Plan: S3-04e 3  
Note: net_time, net_http link and ota on ESP32-C3/S3; the C3 OTA exposed an Espressif QEMU cache bug, fixed in patch 0002 with an upstream issue draft  
Checks: 12 scenarios: 6 pass, 6 twins fail at the intended step; 7 earlier C3 scenarios still pass; patch 0002 applies on 0001  
Commits:
- simora 1fd953c feat(stm32): STM32F767 on Renode, four more STM32 boards in the workbench
- simora b1b6b60 fix(qemu): ESP32-C3 cache refills mapped pages on an invalidation (OTA)
- verino 0435bd2 feat(examples): SNTP, link loss and OTA simulation builds for ESP32-C3 and ESP32-S3

## 2026-11-30 15:52 · Web server on the device (TcpServer)

Plan: S3-04e 3  
Note: Verino vr::net::TcpServer (BSD sockets and W5500) and examples/net_server; Simora W5500 model takes host requests into LISTEN sockets  
Checks: net_server on ESP32, C3, S3, BlackPill+W5500 pass, twins fail; native 134; Verino pytest 174; Simora pytest 263; net_mqtt F767 regression pass  
Commits:
- simora b1b6b60 fix(qemu): ESP32-C3 cache refills mapped pages on an invalidation (OTA)
- simora fc2c7b9 feat(w5500): requests from the host into a LISTEN socket (board.serve on W5500 boards)
- verino 5989db2 feat(net): vr::net::TcpServer and a web server example

## 2026-11-30 16:03 · Nucleo-F446RE and Nucleo-G071RB in the workbench

Plan: S3-04e  
Note: L432KC waits for UM1956: Zephyr's Nano map has PA6 on both D5 and A5  
Checks: pytest 263; workbench template + W5500 MQTT on both boards (Renode)  
Commits:
- simora fc2c7b9 feat(w5500): requests from the host into a LISTEN socket (board.serve on W5500 boards)
- simora 7f29ce2 feat(workbench): Nucleo-F446RE and Nucleo-G071RB boards
- verino c6fd485 feat(boards): add Nucleo-F446RE and Nucleo-G071RB board files

## 2026-11-30 16:10 · Nucleo-L432KC in the workbench

Plan: S3-04e  
Note: UM1956 Table 13; SB16/SB18 pairs kept as one signal  
Checks: pytest 263 (Simora), 179 (Verino); template + W5500 MQTT on L432KC (Renode)  
Commits:
- simora 7f29ce2 feat(workbench): Nucleo-F446RE and Nucleo-G071RB boards
- simora 802e955 feat(workbench): Nucleo-L432KC (Nucleo-32)
- verino bfc6e75 feat(boards): add Nucleo-L432KC; solver knows console pins and solder-bridged pairs

## 2026-11-30 16:18 · Network apps in the workbench on ESP boards

Plan: S3-04e  
Checks: pytest 264; Wi-Fi MQTT example on ESP32, C3, S3-WROOM-1 (QEMU, lamp/set round trip)  
Commits:
- simora 802e955 feat(workbench): Nucleo-L432KC (Nucleo-32)
- simora 49c909c feat(workbench): network apps on ESP boards (Wi-Fi MQTT example)

## 2026-11-30 16:27 · BLE phone in the workbench

Plan: S3-04e  
Checks: pytest 266; BLE UART example on ESP32, C3, S3 (QEMU, connect/write/notify/disconnect)  
Commits:
- simora 49c909c feat(workbench): network apps on ESP boards (Wi-Fi MQTT example)
- simora 6926e3e feat(workbench): BLE apps on ESP boards, the page as the phone

## 2026-11-30 16:44 · Servers on the device from the workbench page

Plan: S3-04e  
Note: EthNet inbound TCP for MACRAW  
Checks: pytest 270; web server examples on ESP32-C3, BlackPill+W5500, ESP32+W5500  
Commits:
- simora 6926e3e feat(workbench): BLE apps on ESP boards, the page as the phone
- simora 658be21 feat(workbench): requests from the page to a server on the device

## 2026-11-30 16:54 · HTTP stub in the workbench

Plan: S3-04e  
Checks: pytest 271; HTTP client example on ESP32-C3 (QEMU)  
Commits:
- simora 658be21 feat(workbench): requests from the page to a server on the device
- simora 80199a1 feat(workbench): HTTP stub the page sets, for apps that are HTTP clients

## 2026-11-30 16:56 · BLE with two phones

Plan: S3-04e  
Checks: pytest 272; Verino ble_uart scenario-two-phones C3/S3 pass, twins fail at step 5  
Commits:
- simora 80199a1 feat(workbench): HTTP stub the page sets, for apps that are HTTP clients
- simora 0952a6f test(wiring): Ethernet sessions carry the HTTP stub too
- simora 504c10e feat(ble): a second phone; step ble: try_connect and expect refused

## 2026-11-30 17:05 · ESP32-S3-WROOM-1 N8 / N8R2

Plan: S3-04e  
Checks: Verino pytest 183; workbench template on the N8 module (QEMU)  
Commits:
- simora 504c10e feat(ble): a second phone; step ble: try_connect and expect refused
- simora 63e2ce2 feat(workbench): ESP32-S3-WROOM-1 N8 module (IO35..37 usable)
- verino 6aa1f4d test(ble): two phones, one at a time, on ESP32-C3 and ESP32-S3
- verino a0fefae feat(boards): ESP32-S3-WROOM-1 without octal PSRAM (N8, N8R2)

## 2026-11-30 17:10 · XIAO ESP32S3 in the workbench

Plan: S3-04e  
Note: solver fix: labelled boards only hand out labelled pins; UART0 kept for the log  
Checks: pytest 272 (Simora), 186 (Verino); module template on XIAO S3 (QEMU)  
Commits:
- simora 63e2ce2 feat(workbench): ESP32-S3-WROOM-1 N8 module (IO35..37 usable)
- simora 0153ae2 feat(workbench): Seeed XIAO ESP32S3
- verino 5e58da8 feat(boards): Seeed XIAO ESP32S3; labelled boards hand out only their pins
- verino 01f1c8d fix(boards): XIAO C3/S3 keep UART0 (D6/D7) for Verino's log

## 2026-11-30 17:19 · ST morpho connectors

Plan: S3-04e  
Note: UM1724 Tables 29 and 32  
Checks: Verino pytest 187, boards check 0 problems; Simora pytest 273  
Commits:
- simora 0153ae2 feat(workbench): Seeed XIAO ESP32S3
- simora 2983d4a feat(workbench): note where a morpho-only pin is
- verino abfc71d feat(boards): ST morpho connectors (Nucleo-L476RG first)
- verino bdd6964 feat(boards): morpho connectors on Nucleo-F411RE and F446RE

## 2026-11-30 17:31 · Nucleo-F767ZI in the workbench

Plan: S3-04e  
Checks: Verino pytest 189; template, W5500 MQTT, web server on F767ZI (Renode)  
Commits:
- simora 2983d4a feat(workbench): note where a morpho-only pin is
- simora be06fd6 docs(plan): G071RB morpho done
- simora 78e11a1 feat(workbench): Nucleo-F767ZI
- verino 08b2baa feat(boards): Nucleo-G071RB morpho connectors
- verino c51d1a0 feat(boards): Nucleo-F767ZI board file; shared pins carry a note

## 2026-11-30 17:42 · Strict timing for five older models

Plan: S3-04c  
Checks: pytest 278; i2c-env BlackPill/C3, i2c-air/misc/meter BlackPill pass strict, twins fail  
Commits:
- simora 78e11a1 feat(workbench): Nucleo-F767ZI
- simora 6ddeffe docs(plan): S3-04e done; -U modules use the same board files
- simora 18b35b3 feat(models): strict measurement times for SHT4x, SHT3x, AHT20, BH1750, ADS1115
- verino 5fd8772 docs(examples): net_mqtt on F767ZI needs JP6 off for SPI MOSI on PA7
- verino 4343b6f docs(examples): the simulator is Simora (formerly Tezgah) in two sdkconfig comments

## 2026-11-30 17:50 · INA219/INA226 strict

Plan: S3-04c  
Checks: pytest 279; i2c-meter/misc BlackPill pass, twins fail  
Commits:
- simora 18b35b3 feat(models): strict measurement times for SHT4x, SHT3x, AHT20, BH1750, ADS1115
- simora 7c2eec7 feat(models): INA219/INA226 first conversion time (strict)

## 2026-11-30 17:55 · I2C read NACK on QEMU

Plan: S3-04c  
Checks: pytest 280; i2c-sht4x-early C3: strict nack pass, lenient pass, twin fail; i2c-env C3 pass  
Commits:
- simora 7c2eec7 feat(models): INA219/INA226 first conversion time (strict)
- simora 1ba9ac8 feat(qemu): I2C read NACK from the model; SHT3x/SHT4x NACK while measuring

## 2026-11-30 18:02 · Renode platform preloaded in the warm process

Plan: S3-02  
Checks: pytest 281; first output 3.8 s / 2.0 s / 1.0 s; BlackPill, MIMXRT1064, F767 scenarios  
Commits:
- simora 1ba9ac8 feat(qemu): I2C read NACK from the model; SHT3x/SHT4x NACK while measuring
- simora 14faf46 perf(renode): the warm process also holds the last board's machine

## 2026-11-30 18:30 · Hibernation of paused Renode sessions

Plan: S3-02  
Checks: pytest 283; BlackPill i2c-env hibernate/wake live; gpio-dht, spi-thermo F767, i2c-env scenarios  
Commits:
- simora 14faf46 perf(renode): the warm process also holds the last board's machine
- simora 67d4d37 feat(live): hibernate paused Renode sessions to disk

## 2026-11-30 20:16 · Wiring view: SPI, morpho, labelled boards

Plan: S3-04  
Checks: pytest 284; headless Chrome screenshots L476RG and XIAO S3  
Commits:
- simora 67d4d37 feat(live): hibernate paused Renode sessions to disk
- simora 6c36481 docs(plan): no warm pool or hibernation for QEMU (40 MB, 0.24 s to the first app line)
- simora 2319b81 feat(web): wiring view for SPI parts, morpho pins and labelled boards
- verino 93c3c9e docs: session handoff (STATUS for design v0.4, 2026-11-30)
- verino 2f6d368 docs(status): only the user's items are open in phase C

## 2026-11-30 20:21 · Board view from the board's header

Plan: S3-04  
Checks: pytest 284; headless Chrome F446RE, XIAO S3  
Commits:
- simora 2319b81 feat(web): wiring view for SPI parts, morpho pins and labelled boards
- simora 4e624e4 feat(web): connectivity boxes styled and shown only when the session has them
- simora cb21b75 feat(web): the workbench board view draws the board's own header

## 2026-11-30 21:19 · Renode I2C parts no longer clash with platform peripherals

Plan: S3-02  
Note: A part named rtc collided with the STM32 RTC; parts are now tzp_<name>.  
Checks: pytest, i2c-io-rtc and Verino arduino_rtc blackpill scenarios  
Commits:
- simora cb21b75 feat(web): the workbench board view draws the board's own header
- verino f9328ba feat(arduino): setup()/loop() sketches, analogRead, examples/arduino_basics
- verino cf6f183 feat(arduino): overridable Print, fixed-size String, examples/arduino_oled
- verino 4034c74 feat(examples): add arduino_spi, unchanged Adafruit MAX31855 on Verino SPI

## 2026-11-30 23:23 · Renode sessions with CAN, Modbus or GPS hibernate

Plan: S3-02  
Note: Services and bridges reconnect after a snapshot Load; scenario step hibernate: true tests it mid-run.  
Checks: pytest 286; Verino can F446 and modbus F401 scenarios with and without hibernate, twins fail  
Commits:
- simora 5058e9c fix(renode): prefix I2C part peripherals so they cannot clash with the platform
- simora fc73b77 feat(live): hibernate Renode sessions with CAN, Modbus or GPS
- verino dd52871 test(design): allow only the recorded D-012 deviation (virtual Print, 0017)
- verino a02487b feat(examples): add arduino_rtc, unchanged Adafruit RTClib with a DS3231
- verino e02d1f9 perf(arduino): delay() and millis() no longer link tone() and the Pwm code
- verino 10423c3 bench(size): Arduino sketches on Verino's Arduino layer vs the stock cores
- verino 1208443 test(examples): hibernate CAN and Modbus sessions mid-run in Simora

## 2026-11-30 23:28 · Industrial buses in live sessions

Plan: S3-02  
Note: CAN, Modbus and GPS traffic streams to the page; the page sends CAN frames, sets Modbus registers and moves the GPS.  
Checks: pytest 288; Verino can F446 and modbus F401 sessions through simora serve and in the browser  
Commits:
- simora fc73b77 feat(live): hibernate Renode sessions with CAN, Modbus or GPS
- simora e51191b feat(live): stream CAN, Modbus and GPS traffic and take bus inputs from the page
- verino fb0cfb2 feat(examples): live Simora sessions for can (F446) and modbus (F401)

## 2026-11-30 23:49 · Logic analyzer in live sessions

Plan: S3-02  
Note: capture collects every edge of the watched pins for up to 2 s; the page draws and measures it.  
Checks: pytest 290; Verino analog BlackPill session through simora serve and in the browser  
Commits:
- simora e51191b feat(live): stream CAN, Modbus and GPS traffic and take bus inputs from the page
- simora c1c02d9 feat(live): logic-analyzer captures of the watched pins
- verino 1526bb4 feat(examples): live Simora session for analog on the BlackPill

