# Phase 6 — older handoff notes

### phase-6/02-c6-engine — done (b2178bc)
- What exists: a table of measurements in the step file; T-023: esp-emulator is the engine of the C6
- esp-emulator 1.6.0 ran Simora's strict models unchanged on the C6, stops exactly on granted time and repeats exactly
- QEMU 20261109 does not reach the app on the C6; six devices are missing
- Next step will use: `--cosim-tcp`, TimeClaim, EnClaim, I2cClaim, SpiClaim (proto/esp_cosim.proto, Apache-2.0)

### phase-6/01-driver-matrix — done (2d697a4)
- What exists: checks/driver_evidence.py (`record-all [spike]`, `matrix`, `family()`), checks/driver_gaps.yaml (reasons),
  "also" boards in spikes/*/sim/run.json; 38 drivers on Xtensa, RISC-V, F4 and two more STM32 families, but ws2812
- Engine faults found: F103 pins ignored open drain (PinParts.cs `WatchMode`); the S3's cores stayed at 40 MHz, so
  busy-waits ran four times long (qemu-patches/0010; docs/upstream/espressif-qemu-s3-cpu-clock.md)
- Workbench: without an I2C part a small chip's I2C pins are free (a keypad fits the ESP32-C3)
- Run: `python3 checks/driver_evidence.py matrix`; next step will use: simora/engines/qemu.py, qemu-build.sh
- 366 of 366 pairs passed in Actions at c14abb4. Open: ws2812 has no STM32 backend (candidate for 6/04)

### phase-6/04a-i2c-memory — done (79f0af3)
- What exists: verino-drivers `eeprom24` (class `Eeprom24`, chips `k24lc256`, `kMb85rc256v`; on its main since 4ba7181), simora/i2cmem.py (`I2cMemory`), models eeprom_24lc256 and mb85rc256v, spikes/i2c-memory (six boards)
- Engines: engines/Stm32I2cV2.cs (G0, L4, F7), ImxrtLpi2c.cs and qemu-patches/0011: a device can refuse its address
  everywhere, a write arrives whole; SHT4x's early read is NACKed on G0, L4 and i.MX RT too
- Next step will use: `RegisterDevice.spi_exchange`, spikes/spi as the pattern for an SPI part with twins
- Run: `bash scripts/scenarios.sh i2c-memory i2c-sht4x-early`

### phase-6/03a-esp32c6-engine — done (582ee05)
- What exists: simora/engines/espemu.py (`EspEmu`, `claims()`), board fields `engine: esp-emu`, `machine: esp32c6`,
  `buses` (pads per bus), tests/test_espemu.py, scenario-esp32c6*.yaml in 20 spikes (24 pairs), env `esp32c6` in the build base
- Next step will use: `EspEmu._events`, `_drive_at(pin, level, chip_ns)`; the `arm_*` methods of engines/qemu.py
- Run: `bash scripts/setup.sh esp-emu`, then `bash scripts/scenarios.sh spi ws2812 i2c-memory`
- Decision: `buses` is required where parts are: the emulator finds a part by its pads, so wrong pins fail as on a board
- Open: Verino's examples have no C6 env (push to verino needs the owner's word)

### phase-6/03b-esp32c6-pins — done (767c45a)
- What exists: simora/engines/esp-part/pins.c → pins.wasm (`sh simora/engines/esp-part/build.sh`, needs clang), run by
  the emulator as a part; `EspEmu.arm_wave|arm_echo|arm_onewire`, `_tell_part`, `_serve_uart`; `board.buses.uart1: {tx, rx}`
- 5 pairs on the C6: gpio-dht (2), gpio-ds18b20, gpio-sonar, cellular; tests/test_esp_part.py runs the module in Node
- Next step will use: pins.c modes (a letter per sensor in `part_on_input`), `pin_sensors(board)`
- Run: `bash scripts/scenarios.sh gpio-dht gpio-ds18b20 gpio-sonar cellular`
- Decision: HX711 and 74HC165 are refused on the C6 (docs/limits.md); keypad, multiplexer, TM1637 moved to 03c
- Open: gpio-dht/scenario-esp32s3 (QEMU, not touched here) failed once locally, the DHT22 read at 2.1 s gave "none"; 24 repeats passed, cause unknown

### phase-6/03c-esp32c6-workbench — done (2379be3)
- What exists: workbench board `esp32c6` (web/templates/esp32c6.cpp), appsession.py (`check_engine`, `session_pads`,
  `_solved_bus_pins`), pins.c modes K, A, T (`arm_keypad|arm_amux|arm_tm1637`), W5500 on the C6 (espemu.py `CS_STANDS`)
- Tasks aquarium-heater and door-code; driver matrix has a C6 column: 37 of 39 drivers, HX711 and 74HC165 refused
- Next step will use: `RegisterDevice.spi_exchange`, spikes/spi as the pattern; record the C6 with `driver_evidence.py`
- Run: `python3 checks/hwcheck_sim.py keypad tm1637 amux`
- Open: the C6 evidence in verino-drivers is on its branch, its main needs the owner's word; Verino's examples have no C6
  env (push to verino needs it too); motor and stepper spikes lock GPIO6, which is I2C on the C6; W5500 on the C6 has no scenario pair

### phase-6/04b-rfid — done (3635f16)
- What exists: verino-drivers `mfrc522` (`Mfrc522::read(Find)`, `result()`; 0c6549c), models/mfrc522.py
  (`Card`), text inputs (`model.input_value`, `type: uid`), page control `cardRow`, spikes/rfid (7 boards), task card-access
- Next step will use: models/mfrc522.yaml and spikes/rfid as the pattern; `lines:` of a model for an interrupt pin
- Run: `bash scripts/scenarios.sh rfid`
- Decision: two cards at once are reported, not sorted out; a UID in YAML must be quoted (`simora check` says so)
- Open: a BlackPill session that polls the reader every 20 ms runs at about half of real time

### phase-6/04c-touch — done (5f0d369)
- What exists: verino-drivers `xpt2046` (`Xpt2046::read()`, `Calibration::from`; eefb3d4), models/xpt2046.py,
  `type: point` inputs, page `bindPen`/`syncPen` (state.js), D/C pin of colour displays in the workbench (`_dc`,
  appparts.py), task check `pixel`, spikes/touch (7 boards), task touch-lamp
- Next step will use: spikes/touch as the pattern; simora/motors.py for a motor behind a driver chip
- Run: `bash scripts/scenarios.sh touch`
- Decision: the pen is given in percent of the screen, so it fits any display; the panel's plate values are assumed
- Open: the CI of verino-drivers starts no jobs (since 2026-12-05 at least): its checks run only by hand

### phase-6/04d-motor-driver — done (dfe4b60)
- What exists: verino-drivers `drv8830` (`drive_mv`, `faults()`; d1fbe85), models/drv8830.py (`motor_state()`: rpm, mode, amps,
  fault), scenario check `expect: {motor: …}` (runexpect.py), `_chip_motors` (live.py), page `chipMotors`, spikes/i2c-motor
  (7 boards), task belt-jam
- Next step will use: spikes/i2c-motor/platformio.ini as the pattern for one more board env
- Run: `bash scripts/scenarios.sh i2c-motor`
- Decision: a chip that drives a motor owns the motor (`motor_state()` of its model); motor values are assumed
- Open: TMC2209 not done; the drivers' CI still starts no jobs

### phase-6/05a-nrf52840-gaps — done (f88a96f)
- What exists: docs/nrf52840.md (works, missing, sizes), spikes/nrf52840 (build.sh, main.c, scenario pair), pins `P0.13`
  (pins.py), nrf52840.repl in `platform_copy` (renode.py)
- Next step will use: `platform_copy` to put Simora's models in; simora/engines/ImxrtLpi2c.cs as the pattern for TWIM
- Run: `sh spikes/nrf52840/build.sh && python3 -m simora run spikes/nrf52840/scenario.yaml`
- Decision: T-024 (units with DMA)
- Open: UART reception and PPI not measured; the spike is not in scripts/scenarios.sh (no PlatformIO project)

### phase-6/05b-nrf52840-models — done (ff08cc9)
- What exists: simora/engines/NrfSerial.cs (`SimoraNrfSerial`: TWI, TWIM, SPI, SPIM by ENABLE), NrfPower.cs (`SimoraNrfPower`,
  `SimoraNrfNvmc`, `SimoraNrfInfo`), `NRF52840_UNITS` (renode.py)
- Next step will use: buses `i2c0`, `i2c1`, `spi0`..`spi3`; TWIM buffers must be in RAM, START only after STOPPED
- Run: `sh spikes/nrf52840/build.sh && python3 -m simora run spikes/nrf52840/scenario.yaml`
- Open: flash writes are not checked (WEN, AND); PPI and UART reception not measured; whether STM32 pins keep an outside
  level over a chip reset (docs/lessons.md) is not checked

### phase-6/05c-nrf52840-backend — done (d833526)
- What exists: on verino's main (src/backends/nrf52.cpp, chipdata/nordic, seven examples with `nrf52840_dk` and
  scenario pairs, change note 0022), simora/engines/NrfUart.cs (`SimoraNrfUart`), GPS and other serial services on `uart1`
- Next step will use: environment `nrf52840_dk`, console `uart0`, TIMER4 and RTC2 taken by Verino, `NRF52840_UNITS` for new models
- Run: in verino/examples/weather `pio run -e nrf52840_dk`, then `python3 -m simora run ../verino/examples/weather/sim/scenario-nrf52840.yaml`
- Open: verino's CI starts no jobs (billing); receive overrun and PPI not measured

### phase-6/05d-nrf52840-analog — done (53ef380)
- What exists: simora/engines/NrfAnalog.cs (`SimoraNrfSaadc` as `adc1`, `SimoraNrfPwm` as `pwm0`..`pwm3`), `NRF52_AIN` (renode.py),
  spikes/pwm-hz with `nrf52840_dk`; `AnalogIn` and `Pwm` on verino's main, examples/analog there
- Next step will use: `analog:` steps on P0.02..P0.05 and P0.28..P0.31, `expect: {pwm: …}` on any pin, Verino's `nrf52840_dk`
- Run: `sh spikes/nrf52840/build.sh && python3 -m simora run spikes/nrf52840/scenario.yaml`

### phase-6/05e-nrf52840-workbench — done (9db04b1)
- What exists: board `nrf52840_dk` (appboards.py), template, evals/fan-knob, `WatchNrf` (PinParts.cs), `Renode.driven`,
  `pwm_ended` (livesignal.py); on verino's main: tools/pins_nrf52.py, board data, W5500
- Next step will use: `checks/hwcheck_sim.py --board nrf52840_dk <example>`; the `l476` scenario pairs as the pattern
- Run: `python3 -m simora eval --selftest --tasks fan-knob`
- Decision: active-low LEDs show off until the firmware drives their pin, on every Renode board

### phase-6/05f-nrf52840-drivers — done (8761eaf)
- What exists: `nrf52840_dk` environments and pairs for 23 bus spikes; `driver_evidence.py record-all --board nrf52840`;
  evidence for 41 of 42 drivers (not ws2812: ESP32 only) on verino-drivers' main (`nordicnrf52` in their platforms)
- Next step will use: the same pattern (generate from the `l476` pairs) for a G4 and a C0 board
- Run: `bash scripts/scenarios.sh accel rfid`
- Open: full set on Actions (run 51334068469): 462 of 463 pairs ok; net_time on the ESP32-C3 failed once, passed 8 of 8 here, cause not found; run 51344183992 repeats the set

### phase-6/06a-stm32g4 — done (968cc07)
- What exists: rules `g4` (stm32gen.py), `g4: true` on `SimoraStm32L4Rcc`, ADC layout `g4`, `G4_ADC` (renode.py), board `nucleo_g474re`;
  pairs i2c-air, spi-thermo, pwm-hz, settings-stress; on Verino's main (36bd49a) with six example pairs
- Next step will use: `python -m simora.stm32gen --import STM32C071RB.json`, Verino commit 36bd49a as the pattern
- Run: `bash scripts/scenarios.sh i2c-air spi-thermo`
- Decision: step 06 split into 06a, 06b (C0) and 06c (RT1064 on the workbench)
- Open: no driver evidence on the G4 yet

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [01-driver-matrix](../steps/phase-6/01-driver-matrix.md) | done | 2d697a4 |
| [02-c6-engine](../steps/phase-6/02-c6-engine.md) | done | b2178bc |
| [03a-esp32c6-engine](../steps/phase-6/03a-esp32c6-engine.md) (03 split) | done | 582ee05 |
| [03b-esp32c6-pins](../steps/phase-6/03b-esp32c6-pins.md) | done | 767c45a |
| [03c-esp32c6-workbench](../steps/phase-6/03c-esp32c6-workbench.md) | done | 2379be3 |
| [04a-i2c-memory](../steps/phase-6/04a-i2c-memory.md) (04 split) | done | 79f0af3 |
| [04b-rfid](../steps/phase-6/04b-rfid.md) | done | 3635f16 |
| [04c-touch](../steps/phase-6/04c-touch.md) | done | 5f0d369 |
| [04d-motor-driver](../steps/phase-6/04d-motor-driver.md) | done | dfe4b60 |
| [05a-nrf52840-gaps](../steps/phase-6/05a-nrf52840-gaps.md) (05 split) | done | f88a96f |
| [05b-nrf52840-models](../steps/phase-6/05b-nrf52840-models.md) | done | ff08cc9 |
| [05c-nrf52840-backend](../steps/phase-6/05c-nrf52840-backend.md) | done | d833526 |
| [05d-nrf52840-analog](../steps/phase-6/05d-nrf52840-analog.md) (05d split) | done | 53ef380 |
| [05e-nrf52840-workbench](../steps/phase-6/05e-nrf52840-workbench.md) | done | 9db04b1 |
| [05f-nrf52840-drivers](../steps/phase-6/05f-nrf52840-drivers.md) (05e split) | done | 8761eaf |
| [06a-stm32g4](../steps/phase-6/06a-stm32g4.md) (06 split) | done | 968cc07 |
| [06b-stm32c0](../steps/phase-6/06b-stm32c0.md) | done | 8721152 |
| [06c-imxrt1064-workbench](../steps/phase-6/06c-imxrt1064-workbench.md) | done | 65e01ca |
| [07-drivers-g4-c0](../steps/phase-6/07-drivers-g4-c0.md) | done | a07c81f |

### phase-6/06b-stm32c0 — done (8721152)
- What exists: rules `c0` (stm32gen.py), `c0: true` on `SimoraStm32G0Rcc`, ADC layout `c0`, `C0_ADC` (renode.py), board `nucleo_c071rb`;
  pairs i2c-air, spi-thermo, pwm-hz, settings-stress; on Verino's main (d89d736) with six example pairs
- Next step will use: `BOARDS` and `BOARD_PINS` (appboards.py) as for `nrf52840_dk`, for the RT1064
- Run: `bash scripts/scenarios.sh i2c-air spi-thermo`
- Open: no RTC, no driver evidence on the C0

### phase-6/06c-imxrt1064-workbench — done (65e01ca)
- What exists: board `mimxrt1064_evk` (appboards.py), template, simora/engines/ImxrtAdc.cs (`SimoraImxrtAdc`), spikes/imxrt-pads; on
  Verino's main (0fca9d6): tools/pins_imxrt.py, board and pad data, W5500 for `vr::net`
- Next step will use: the `l476` scenario pairs and `driver_evidence.py record-all --board`, as in 05f
- Run: `bash scripts/scenarios.sh imxrt-pads`
- Decision: step 07 added (drivers on G4 and C0): the phase's goal is every driver on every family
- Open: Verino does not write the pad multiplexer, so a real EVK needs that first (Verino C-65); no CAN on this workbench board

### phase-6/07-drivers-g4-c0 — done (a07c81f)
- What exists: `nucleo_g474re` and `nucleo_c071rb` in 24 bus spikes and 10 checklists; evidence for 41 of 42 drivers on both (not
  ws2812: ESP32 only) on verino-drivers' main (d92c161); Verino's pin solver hands out ADC1 inputs only (586015a)
- Next step will use: `python3 checks/driver_evidence.py matrix`
- Run: `bash scripts/scenarios.sh accel rfid`
- Open: full set on Actions: 532 of 532 pairs ok (run 51358439484); net_time on the ESP32-C3 failed once before, cause not found

### phase-8/01-stm32-bus-setup — done (941dc3c)
- What exists: `simora/engines/ChipSetup.cs` (`Missing(needs)`), `Needs(bus, text)` on SocketI2C.cs and SocketSPI.cs,
  `stm32gen.bus_needs(chip, bus)`, `Renode.setup_faults()` (the hint), Stm32F1Afio.cs, spike chip-setup (six lines).
- Next step will use: the needs format `label:addr,mask,value&...|...;...` (header of ChipSetup.cs).
- Run: `bash scripts/scenarios.sh chip-setup`; full set in Actions run 51382214087: 538 of 538 pairs.
- Decision: T-025 (on by default, `lenient: true` turns it off).
- Open: the docs/models.md header is not covered by a test; `models --markdown` prints the table only.

### phase-8/02-rt1064-pads — done (8ca2169)
- What exists: `simora/imxrtgen.py` (`bus_needs("lpi2c1")`), ImxrtRegs.cs (IOMUXC and CCGR read back), chipdata/nxp, chip-setup on
  the RT1064. Verino note 0026: `pad_route()` in mcuxpresso.cpp, tables in mcuxpresso_pads.h.
- Next step will use: `needs(bus, bridge)` in renode.py (one branch per family), ChipSetup.cs.
- Run: `bash scripts/scenarios.sh chip-setup`; all 27 RT1064 pairs ran here, today's firmware without pads failed first.
- Open: LPUART, PWM, CAN, ADC and GPIO pads are written by Verino but not checked by Simora; the clock tree is assumed.

### phase-8/04-stm32-more-units — done (7b0714a)
- What exists: ClockGate.cs (`stm32gen.clock_gates`), UartPins.cs (in front of the console and the service UARTs), `AnalogPins` on both
  ADC models (`stm32gen.analog_pins`), `Renode._strict_stm32`; chip-setup stages GPIO, ADC, UART, PWM and a hibernated pair;
  `absent` for pwm expectations; `compile_models` before scenarios.sh runs several engines.
- Measured first: all but PWM passed before, on six lines.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Full set: Actions run 51407357955, 535 of 541 pairs; the six others were chip-setup twins that failed where they should, but whose
  first comment line named the old step number. Corrected, and all ten chip-setup pairs ran again here.

### phase-8/03-nrf52840-psel — done (2524284)
- What exists: `Strict`, `Lacks()` and the GPIO direction check in NrfSerial.cs, `Strict` in NrfUart.cs, chip-setup on the nRF52840.
- Measured first: ENABLE and PSEL.SCL/SCK were already enforced; only SCK's GPIO direction got through. TWIM and UARTE pins are not
  checked in GPIO, as Nordic demands those settings only while the unit is off.
- Next step will use: chip-setup's `NO_SCL()`-style macros (one block per family) and `Renode.setup_faults()`.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Full set: Actions run 51398028694, every pair ok.
