# Phase 36: Verino on the NuMicro M031/M032

### phase-36/01 — done (55e5d64)
- What exists: verino 605ab65: src/backends/numicro.cpp (`Pin`, `Uart`, `Timer`, time, log), numicro_pins.h from tools/update_nuvoton_pins.py (`ROUTES`), families.json "nuvoton", chipdata/nuvoton/m031, chipdata/boards/numaker_m032se.yaml, tools/platformio/numicro; change note 0037.
- Next step will use: `ROUTES` + `pin_route(table, unit, role, unit << 4 | role, pin)` for I2C, SPI and USCI; the `mcuxpresso.cpp` bus locks as pattern; i2c0/1, spi0 and USCI models of 34/06 and 34/07.
- Run: `python3 -m simora run ../verino/examples/timer/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se`)
- Decision: Simora keeps its copy of the platform (projects without Verino, the wheel); a test keeps both the same.
- Open: 8.8 KB of flash for timer, button and gps: about 3 KB of it is the software floating point of the log formatter's `%f`, there even when no line uses it.

### phase-36/02 — done (9e67b61)
- What exists: verino 3a93eb1: `I2c` (I2C0/1), `Spi` (SPI0), `detail::device_id` and vr::net on a W5500 in src/backends/numicro.cpp; pairs on the M032SE for weather, buses, net_http, spikes/faults (unplugged, noisy, stuck) and spikes/spi-mode (four modes, too fast).
- Measured (report.json): I2C 400 kHz as asked, SPI 8 MHz as asked, 9.6 MHz where the W5500 asks for 10; flash weather 14.1, buses 10.0, net_http 15.9 KB.
- Next step will use: `ROUTES` in verino tools/update_nuvoton_pins.py for PWM, ADC and timer pins; `timer_of()`, `Timer` takes TIMER0..3 in order.
- Run: `python3 -m simora run spikes/faults/sim/scenario-m032se-stuck.yaml` (after `pio run -e numaker_m032se` there)
- Decision: the USCI units and QSPI0 stay unused: nothing needs them yet.
- Open: with equal halves SCL is low for 1.25 us at 400 kHz, the data sheet asks for 1.3; the manual is silent, a board has to show it.

### phase-36/03a — done (46b3cf7)
- What exists: verino 69731b2: `AnalogIn`, `AnalogStream` (timer, ADC, PDMA channel 0), `Pwm` (PWM0/1), `Counter`/`Encoder` (soft_counter.h) in src/backends/numicro.cpp; pairs on the M032SE for analog, stream, knob, spikes/pwm-hz, stream-start.
- Measured: 20 000 samples/s; two PWM pins of one counter move together with `set_hz`; flash analog 10.0, stream 9.3, knob 10.3 KB.
- Next step will use: `device_id()` in numicro.cpp as pattern for the flash controller (ISP); the settings, watchdog and sleep parts of nrf52.cpp; third_party/freertos needs a port for the M0.
- Run: `python3 -m simora run ../verino/examples/analog/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se` there)
- Decision: 36/03 split into 03a and 03b; BPWM stays unused; counters by interrupt, because the timers count on their own pins only.
- Open: millivolts assume an AVDD of 3.3 V (the band-gap channel is not modelled).

### phase-36/03b — done (2f875d0)
- What exists: verino 2320b18: `vr::Settings` (`numicro_flash()`, a wait loop in RAM), `vr::watchdog`, `vr::sleep` (`idle()`, `lirc_hz()`), FreeRTOS (M0 port) in src/backends/numicro.cpp; pairs on the M032SE for settings, watchdog, sleep, rtos, spikes/power-cut, settings-stress and the new time-kept.
- Measured: after 96 erased pages and seven sleeps `millis()` is off by less than 1 ms, also with the 38.4 kHz oscillator 12 % too fast; flash settings 11.5, watchdog 8.8, sleep 10.7, rtos 17.1 KB (9.4 of 16 KB RAM).
- Next step will use: verino chipdata/boards/numaker_m032se.yaml and src/backends/numicro_pins.h for the pin solver; `OWN_BOARDS` and `BOARDS` in simora/appboards.py; 16 KB of RAM is the limit for apps with tasks.
- Run: `python3 -m simora run spikes/time-kept/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se` there)
- Decision: the watchdog takes the next longer of its nine intervals (1 s asked gives 1.7 s), never a shorter one; deep sleep is Power-down mode and a restart.
- Open: rows of docs/features.md come with 36/04; CAN is refused in words, the chip has none.

### phase-36/04 — done (7db45a2)
- What exists: verino 3fc9032: `tools/pins_numicro.py` (`solve`); simora: `numaker_m032se` in `BOARDS` and `BOARD_PINS`, web/templates/numaker_m032se.cpp, `WatchNumicro` in PinParts.cs; `OWN_BOARDS` is gone.
- Measured: 11 examples with twins, the W5500 dashboard in the page only, 13 features (CAN and BLE refused in words), 26 tasks, 68 pin checks; rows in docs/features.md, parts.md, pins.md.
- Next step will use: gpio-dht, gpio-ds18b20, gpio-scale and gpio-sonar already have their pairs on the M032SE (`[env:numaker_m032se]` in each platformio.ini as pattern).
- Run: `python3 checks/task_matrix.py --boards numaker_m032se --tasks responsive-probe`
- Decision: a project's zip says that the board is programmed with Nuvoton's own tool: the PlatformIO platform has no upload.
- Open: a 1-Wire part did not see an open-drain pin of the M032 (fixed, docs/lessons.md); `platforms` of those four drivers is for 36/05.

### phase-36/05 — done (0732ece)
- What exists: `scenario-m032se.yaml` with its twin in 24 more spikes (accel ... cellular) and 2 pairs in driver-faults; `numaker_m032se` in the run.json of i2c-mux, keypad, shift165, tm1637; verino-drivers 583ab8e: `numicro` in 47 `platforms`, evidence.
- Measured: 46 of 47 drivers run on the M032 unchanged (ws2812: the ESP32's RMT); 35 of them in one firmware take 35.4 KB of flash and 3.2 KB of RAM and answer an unplugged part as on the BlackPill.
- Next step will use: a full run on Actions (`names` empty), docs/reports/TEMPLATE.md, CHANGELOG.md; the version becomes 0.4.0; phase 37's STATUS table.
- Run: `bash scripts/scenarios.sh driver-faults i2c-env`; `python3 checks/driver_evidence.py matrix`
- Decision: `gaps()` asks for the M032 (`m0`) of every driver from now on.
- Open: nothing; no driver had a fault.

### phase-36/06 — done (ae8e997)
- What exists: version 0.4.0, docs/reports/2026-12-30-phase-36-phase-end.md, docs/history/decisions-archive.md; checks/init_missing.py says which condition did not hold.
- Measured: run 52731843981 had 3 of 32 jobs red: i2c-hand (U8g2 left the registry), idf-c3 (`init.wired`), page hints (`renode.model_file`: a class name per file). Run 52756780223: 1149 pairs ok,
  31 of 32 jobs green; the page check met its 30 s limit because the server read every scenario for each page (`model.catalog(proof=False)`), green in run 52777095166.
- Run: `python3 -m pytest -q tests/test_proof.py`
- Open: after ae8e997 the full set of scenarios was not run again: the change touches the page and the evidence in reports, i2c-bmp280's 16 pairs passed.

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [36/01-numicro-first-app](../steps/phase-36/01-numicro-first-app.md) | done | 55e5d64 |
| [36/02-numicro-buses](../steps/phase-36/02-numicro-buses.md) | done | 9e67b61 |
| [36/03a-numicro-signals](../steps/phase-36/03a-numicro-signals.md) | done | 46b3cf7 |
| [36/03b-numicro-settings-sleep](../steps/phase-36/03b-numicro-settings-sleep.md) | done | 2f875d0 |
| [36/04-numicro-workbench](../steps/phase-36/04-numicro-workbench.md) | done | 7db45a2 |
| [36/05-numicro-drivers](../steps/phase-36/05-numicro-drivers.md) | done | 0732ece |
| [36/06-gate](../steps/phase-36/06-gate.md) | done | ae8e997 |
