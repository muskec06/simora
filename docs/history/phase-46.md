# Phase 46 — older handoff notes

### phase-46/03c — done (e9fe469)
- What exists: 19 more libraries in spikes/libraries (`Lib` takes wires as well as an address; `PINS`, `SERVICES`, `FLAGS`, `known()`, `other_steps`), docs/libraries.md: 99 of 104 rows, 5 are the libraries' own limits (`GAPS`).
- Mended: the clock of the ESP32-C3 (QEMU patch 0046), Search ROM of the DS18B20 (0047, PinParts.cs), edges of pin parts on Renode timed to the instruction, the ILI9341's mirrored glass, the SX1262's name, MAX17048.
- Verino: `tft` showed an ILI9341 mirrored; mended in verino-drivers 8ebc9ec.
- Next step will use: `SERVICES` for services of a scenario; a library without a part has an empty model.
- Run: `python3 checks/libraries.py --check` (4 minutes, after `pio run` in the spike)

### phase-46/03b — done (8736b79)
- What exists: I2C time and refused bytes in Stm32I2c.cs, Stm32I2cV2.cs, SocketI2C.cs; QEMU patch 0045; `i2c_refused` of a model (bytes whose last one the part refuses); spikes/i2c-time.
- docs/libraries.md: 60 of 60; `GAPS` in gen.py is empty.
- Judged: run 53189753289; its page job was red because checks/heap_loss.py had lost its longer run in 46/02, mended.
- Next step will use: `Lib` and `SKETCHES` in spikes/libraries/gen.py, which know I2C parts only.
- Run: `python3 checks/libraries.py --check`
- Open: nRF52840, Nuvoton and i.MX RT units know no refused byte.

### phase-46/03a — done (0add5de)
- What exists: spikes/libraries (`gen.py`: `Lib`, `SKETCHES`, `GAPS`, `scenario()`), checks/libraries.py (each library with its own twin) → docs/libraries.md: 30 libraries, two boards, 56 of 60 run.
- Seven faults were the models': simora/secondaddr.py (`SECOND`: FRAM identity at 7Ch, `Mpu9250` with its AK8963), DATA_RDY, SCD4x settings and modes, VL53L0X for ST's API, INA219/226 held results, AHT20.
- Next step will use: `GAPS` in gen.py; what goes away there must appear in the table.
- Run: `python3 spikes/libraries/gen.py && python3 checks/libraries.py --check` (about a minute, after `pio run` in the spike)
- Open: MAX17048 (a refused byte), FRAM identity on QEMU (addresses above 77h), Adafruit_VL53L0X on STM32 (I2C without time): 46/03b.

### phase-46/02 — done (84a789e)
- What exists: step key `after:`; `simora run --late TIME` and the input `late` of ci.yml; simora/margins.py (`narrow`), notes of `simora check`, `window_s`/`took_s` in the report; about 790 waits widened.
- Judged: run 53157160969 (1280 of 1285 pairs; the 5 were ws2812 twins widened too far) and the late run 53157174314; the mended ones again in 53171531747 and 53171541702, all right.
- Next step will use: a scenario whose inputs follow the firmware says `after`, not `at`.
- Run: `python3 -m simora run --late 200ms <scenario>`
- Open: six pairs measure a time from power-on and do not pass late: time-kept (2), verino's power (esp32, m032se) and sleep with a button (esp32, esp32c3). Twins wrong only in a share of the run are not judged late.

### phase-46/01 — done (8ab0851)
- What exists: `board.timing: strict|warn`; `RegisterDevice.too_early(until, what, real)` and `told` (simora/model.py), asked in 17 models; report `too_early`; live message `timing`; the switch in the head of Events.
- Next step will use: a new model asks `too_early()` only where a right driver never comes; busy bits and an EEPROM's silence stay true.
- Run: `python3 checks/web_page.py early_f411 early_c3`
- Decision: T-061. Open: a DS18B20 read too early is not told (the engine plays it).

### phase-42 to 45 gates — done (722a7e9)
- What exists: version 0.13.0, one report for the four phases; full Actions run 53134565374 on acf8580 (1281 pairs right; the page job mended, judged again by run 53146784277).
- Found: a restart of an STM32F4 read as a power-on since 45/05; the timing switch of the page too narrow. After a change of ClockTree.cs run verino's watchdog, spikes/coverage and own-stm32; after one of the page `checks/web_page.py usability first`.
- Next step will use: the list of short waits in spikes/ (46/02).

### phase-46/03d — done (d03cc72)
- What exists: sketches gps, modbus, net (C3) in spikes/libraries; `Lib` with the model "service" is the line of a service; docs/libraries.md: 107 rows run, 9 are the libraries' own limits.
- Found: an undriven input with its pull-up on reads 0 on QEMU and Renode; step 46/03e says how each chip tells its pulls. Bounce2 and Encoder wait for it (Encoder 1.4.4 does not know the STM32F4).
- Next step will use: `level_of()` in hw/gpio/esp32_gpio.c (`ext` is 0 until a test drives it), `iomux_of()`; `drive()` in simora/engines/renode.py (`OnGPIO`).
- Run: `python3 checks/libraries.py --check`

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [46/01-timing-in-the-workbench](steps/phase-46/01-timing-in-the-workbench.md) | done | 8ab0851 |
| [46/02-margins-in-scenarios](steps/phase-46/02-margins-in-scenarios.md) | done | 84a789e |
| [46/03a-known-libraries, I2C](steps/phase-46/03-known-libraries.md) | done | 0add5de |
| [46/03b-known-libraries, engines](steps/phase-46/03-known-libraries.md) | done | 8736b79 |
| [46/03c-known-libraries, SPI and pins](steps/phase-46/03-known-libraries.md) | done | e9fe469 |
| [46/03d-known-libraries, serial and network](steps/phase-46/03-known-libraries.md) | done | d03cc72 |
| [46/03e-known-libraries, pulls of undriven inputs](steps/phase-46/03-known-libraries.md) | done | b68d8e7 |
| [46/03f-known-libraries, ESP-IDF](steps/phase-46/03-known-libraries.md) | done | ed0470f |
| [46/04-a-cubemx-project](steps/phase-46/04-a-cubemx-project.md) | deferred | waits for a project of the owner's |
| [46/05-gate](steps/phase-46/05-gate.md) | pending | |

### phase-46/03e — done (b68d8e7)
- What exists: `pulled_up()` in hw/gpio/esp32_gpio.c (patch 0048), simora/engines/Pulls.cs (`Watch`, `Drive`, `Told`), spikes/pulls (nine boards), Bounce2 and Encoder in spikes/libraries.
- Mended beside it: an nRF52840 session written to disk loads again (NrfPower.cs); `_watching` in simora/engines/renode.py sets a model's hooks again after it.
- Run locally: all 315 QEMU scenarios that were built, 130 of Renode with inputs; the full run on Actions is the judge.
- Next step will use: nothing of this; 03f takes ESP-IDF components from Espressif's registry (does the network let them in?).
- Open: pulls on the i.MX RT; on the C5 and C6 an undriven input always reads 1.

### phase-46/03f — done (ed0470f)
- What exists: spikes/idf-{lib,sensors,pins,spi,lvgl,net} (36 components of Espressif's registry; spikes/libraries/components.py writes all but main.c), spikes/idf-wires (ESP32, S3, C3), a second table in docs/libraries.md.
- Mended: RMT receive and levels at their true times, SPI phases of odd bits and dummy clocks, CS_KEEP_ACTIVE (patch 0049: simora_rmt_rx.h, `esp32_spi_header`, `esp32_gpio_cs`, `tz_warp_hold`); SHT3x periodic mode; ILI9341 reset.
- Not in it: espressif/mpu6050 does not build with ESP-IDF 6.1; esp-modbus has an LGPL file.
- Next step will use: nothing of this; 04 takes a CubeMX project, best one of the user's own.
- Run: `bash scripts/scenarios.sh idf-wires idf-pins`
- Open: RMT carrier, glitch filter and DMA.
