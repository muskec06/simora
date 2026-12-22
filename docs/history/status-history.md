# Status history (archive)

The full STATUS.md as it stood on 2026-12-03, before it was shortened. Not read at session start; search it when
an old detail is needed. New entries go to STATUS.md (short) and docs/reports/ (per stage).


- **Stage:** S0 done (2026-11-20); S1 planned (`docs/plan/S1.md`)
- **Next task:** S3-09a voltmeter and oscilloscope on a pin (`docs/plan/S3.md`; S3-09 from the Velxio review, 2026-12-03). S3-06/S3-07 deferred: Simora is not published for now.
- **Last updated:** 2026-12-03

## Done

- Repository created from Verino phase C (Verino decision D-049): design draft, lessons from Verino,
  S0 plan, Renode spike copied from Verino `tests/renode`.
- S0-01: the spike passes 8/8 from this repository.
- S0-02: Verino's BME280 driver on Renode reads an external Python model over a socket bridge; input
  change and negative twin pass; Renode I2C gaps recorded in docs/lessons.md.
- S0-03: model format = YAML register file + behaviour class (`simora/model.py`, `models/bme280.*`).
- S0-06: `python -m simora run` drives Renode over its monitor, writes `report.json`; scenario and its
  failing twin checked by `spikes/bme280/check.sh`.
- S0-04: ESP32 on Espressif QEMU with Simora's patch (I2C bridge, exact run control); the same model
  and scenario steps pass on STM32/Renode and ESP32/QEMU (`spikes/bme280/check.sh`).
- S0-05: LabWired 0.26.0 runs the STM32 build with its own BME280 model; not the ESP-IDF build.
- S0-07: `docs/s0-findings.md`: engines compared, decisions T-009..T-011, product recommendation.
- S1-01: formats fixed as JSON Schema; `simora check` and a check before every run.
- S1-02: QEMU deterministic by default (icount 5); bridge probes and twins run first in check.sh.
- Network evaluation (docs/network.md, T-012): QEMU has no Wi-Fi; ESP-IDF 6.1 over its emulated Ethernet
  gets DHCP and talks HTTP to the host, also under run control and -icount. Board option `network: user`.
  Verino's `vr::net` (D-050) and `examples/net_http` pass their scenario.
- S1-09/S1-10: scenarios host HTTP and MQTT services and pull the network link; checked with Verino's
  net_http and net_mqtt examples (`spikes/net-esp32/check.sh`).
- S1-04: GPIO in scenarios on both engines (QEMU patch: ESP32 GPIO model); `checks/verino_examples.py`.
- S1-03: SPI parts on both engines, chip select by pin (QEMU patch: ESP32 SPI DMA + bridge); MCP3008 and
  W25Q32 models; `spikes/spi` with twins in the same check.
- S1-05: models SSD1306 (picture as PNG and hash in the report) and LIS3DH (data-ready pin driven from the
  model); `spikes/accel`, `spikes/oled`. Finding: the Verino SSD1306 driver's font loses glyph columns.
- First real use: the BME280 scenario checked Verino's new link-time optimisation option (C-06) on a
  firmware 21 % smaller, with no hardware.
- S2-10: Verino in CubeMX mode on STM32G0 (Nucleo-G071RB) and STM32L1 (L152 Discovery) in Renode: blink
  timing and EXTI button pass (`spikes/families`); own G0 EXTI model, board `systick_hz`.
- S2-01b: ESP32 pin wake-up in QEMU (EXT0, EXT1, GPIO); Verino's sleep example has a button scenario.
- S2-02: UDP services over QEMU filter-redirectors: SNTP and DNS stubs (`spikes/net-esp32` sntp scenario).
- S2-03: ESP32 RMT transmitter in QEMU; `expect: ws2812` decodes LED frames from the pin (`spikes/ws2812`).
- S2-09: STM32F4 flash store and STOP-mode sleep run in Renode (reset macro, RTC wake-up on EXTI 22).
- S2-01c: ESP32 timing in QEMU: the two cores froze each other for up to a scheduler slice under icount
  (100 us kick in the patch); light sleep 528 -> 508 ms, boot 0.7 -> 0.4 s.
- S2-09 (rest): STM32F4 STANDBY in Renode (Simora PWR model: halt at WFI, reset on RTC or WKUP wake-up).
- S2-12/S2-13: ESP-NOW (UDP to an espnow service; factory MAC in eFuse) and BLE (NimBLE over UART HCI to a
  controller model that plays the phone) for simulated ESP32s.
- S2-11: W5500 MACRAW + a frame network (ARP, DHCP, UDP services, TCP proxy) and hardware SPI chip select in
  QEMU: ESP-IDF's W5500 driver and lwIP run Verino's MQTT and ESP-IDF's SNTP on ESP32 + W5500.
- Verino's portable MQTT client runs on BlackPill + W5500 against the scenario broker (W5500 reply wait once
  per SEND: 213 s -> 16 s wall).
- S2-08: W5500 Ethernet model on the SPI bridge (TCP to services, UDP handlers, DHCP, cable input); Verino's
  net_http and net_time run on BlackPill + W5500 with the same scenarios' services as on ESP32.

- S2-14: watchdogs and reset reasons on both engines (Simora IWDG + RCC reset flags for Renode; QEMU's TIMG
  watchdog as is); `expect: {uart, absent: true}` for "no restart"; Verino's watchdog example passes.
- S2-15: Modbus RTU slaves on a device UART for both engines (generic serial link: QEMU -serial socket, Renode
  socket terminal); Verino's modbus example passes on ESP32 and BlackPill.
- S2-16: SD card model (SDHC in SPI mode, FAT16 image; scenarios put and check files); Verino's sdlog example
  passes on ESP32 and BlackPill.
- S2-17: CAN for both engines (QEMU TWAI on a Simora bus bridge, Renode STMCAN with a C# bridge); Verino's can
  example passes on ESP32 and Nucleo-F446RE.
- S2-18: ESP32-S3 machine (run control, GPIO with interrupts, TWAI, Ethernet, watchdog, start-up fix); five
  Verino examples pass on it.
- S2-19: ESP32-S3 I2C (ESP32 model in S3 mode), GP-SPI2/3 with GDMA and LEDC with waveforms on the pins;
  accel, spi and pwm-hz spikes pass on esp32s3. Still missing there: RMT, ADC readings.
- S2-20: STM32G071 (Nucleo-G071RB) for Verino's stand-alone mode: Simora G0 RCC model, IWDG on G0, EXTI links
  kept on timer pins, per-model I2C read-ahead; three examples and three spikes pass on it.
- S2-21: STM32F103 (Blue Pill) for Verino's stand-alone mode: Simora F1 RCC model, IWDG, SPI, FLASH_ACR and
  bit-band aliases added to the platform copy; three examples and three spikes pass on it.
- S2-22: STM32 platforms generated from stm32-data (`platform: stm32:<CHIP>`, `simora/stm32gen.py`, rules for
  F1, F4, G0). All 62 STM32 scenarios run on generated platforms; F103 gains CAN; STM32F401RE added from data
  alone (three Verino examples pass). Chips with data: F103C8/RB, F401CC/CE/RE, F405RG, F411CE, F446RE,
  G071RB, G0B1RE.
- S2-23: STM32L4 rules in the generator (Simora L4 RCC model, IWDG on L4, PWR/FLASH_ACR read back); seven
  Verino examples and spikes pass on a generated STM32L476RG. Chips with data now include L432KC, L452RE, L476RG.
- S2-24: channel DMA model for F1, G0 and L4 (requests read from the peripheral, DMAMUX/CSELR need no model);
  Verino's SPI and UART receive DMA pass on generated F103, G071 and L476.
- S2-25: flash controller model for F1 (FPEC), G0 and L4 (`Stm32Flash.cs`: key sequence, page erase by PER+STRT, bank 2
  on L4, ACR and OPTR read back); the F1 and L4 platforms had plain memory, G0 Renode's F4 controller. Verino's
  `vr::Settings` passes on generated F103, G071 and L476 (`examples/settings` with twins, spike `settings-stress`).
  Programming stays plain writes to the flash memory: the model does not check that a unit was erased.
- S2-26: L4 PWR model (`Stm32LpPwr.cs`: CR1.LPMS, CR3/CR4/SR1/SCR, STANDBY by WKUP1 or the RTC timer, reset with the
  flags kept) and the F4 RTC model on the L4 platform (same layout; lines 18 and 20). Verino's `vr::sleep` passes on a generated
  L476RG: spike `stm32-sleep`, 16 steps, with a twin. F1 sleep needs an RTC model first (Renode has none).
- S2-27: G0 sleep. `Stm32G0Rtc.cs` (RTC v3: ICSR/SR/SCR, WPR lock, wake-up timer, backup domain kept over reset) and the PWR model
  reused for G0 (`rtcIsr: -1`); PA0 is WKUP1 on G0 too. Verino's `vr::sleep` passes on a generated G071RB: spike `stm32-sleep`, 16 steps,
  with a twin; F4 and L4 still pass.
- S2-28: F1 sleep. `Stm32F1Rtc.cs` (32-bit counter, PRL/CNT/ALR in configuration mode, ALRF, state kept over reset) and the F4 PWR model reused
  for F1 (`rtcIsr: -1`, same CR/CSR bits). Verino's `vr::sleep` passes on a generated F103C8: spike `stm32-sleep`, 16 steps, with a twin;
  F4, L4, G0 still pass. Sleep now covers every stand-alone family.
- S2-29: F1 and L4 ADC (`Stm32Adc.cs`, layouts "f1" and "l4": single software-started conversions, VREFINT, temperature sensor; L4 factory VREFINT_CAL
  written at 0x1FFF75AA for VDDA 3.0 V, F1 VREFINT 1.20 V). `analog` steps and `adc_channel(pin, family)` cover F4, F1 and L4 (L4 pin table). Verino's
  `examples/analog` passes on Blue Pill and Nucleo-L476RG with twins; F4 unchanged. Open: AnalogStream outside F4.
- S2-30: G0 ADC: layout "g0" in `Stm32Adc.cs` (Renode's own G0 ADC does not keep the sampling-time bits, so HAL_ADC_Init failed on the read-back; the new
  model has CCRDY, EOCAL, CHSELRMOD sequencer mode, factory VREFINT_CAL at 3.0 V). `examples/analog` passes on Nucleo-G071RB with a twin; the other three unchanged.

- S3-06 evaluations of the workbench assistant (2026-12-01..02, `docs/evals/`): 21 tasks in three levels (basic, hard,
  debug: bug hunts, a register map, a vague request, features added to working apps, a timing task), each with a
  broken twin (`simora eval --selftest`); 13 rounds, OpenRouter $8.02. Combined report (Turkish, kept current):
  https://claude.ai/artifact/YP4AbhWr8rKKBm39ZffMpF. Haiku 5.5 passed 66/66 OpenRouter runs at about a cent per pass and
  is now the default model (`agent.RECOMMENDED`); Sonnet 5.5 runs locally as a subagent (48/48). Most failed builds were
  Verino-specific: the failed-build answer now lists every compiler error and the pins.h names, prompt v4.2 names the
  pitfalls, Verino change note 0020 added vr::High/Low, I2cDevice::write_read and a message for `!err`. Found and
  fixed on the way: grading on the model's leftover session, instant LED checks (now lit/dark), renode.log filling the
  disk and a firmware stuck on unmapped memory (stopped after 1000 accesses, reported with pc and function), press on a
  button part, output-limit stops, grading before the engine started.

- S3-04 visual parts (2026-12-02..03): DC motors on TB6612, L298N, DRV8833 truth tables (`simora/motors.py`), steppers on
  A4988 and ULN2003/28BYJ-48 with lost steps (`simora/steppers.py`), fans (2-wire and 4-wire with PWM and tach), scenes
  `tank` and `room` (`simora/scenes.py`), joystick, rotary encoder, 7-segment display (`simora/panel.py`) and an NTC
  (Beta equation). Multi-pin parts split into `<NAME>_<ROLE>` pins.h names; the web page draws them. QEMU takes timed
  pin inputs (`I pin level at_ns`) for encoder turns and tach pulses. Not modelled: matrix keypads and multiplexed
  displays (need microsecond pin answers), tach on Renode, BLDC/FOC.
- QEMU slice clock fix: `run_for` asks for the time left to the slice end, so overshoots no longer add up (0.30 s per
  20 s before); timed inputs are scheduled against the engine's real clock.
- Eval round 15 (2026-12-03, `docs/evals/2026-12-03-r15.md`): 8 new tasks for the visual parts (29 in all); Sonnet 5.5
  local 7/7, no failed builds; found and fixed: part_input dropped `input`, press did not reach encoder switches.
- S3-08 (low-effort steps without publishing): a proof tier per model (modelled / twin / hardware, `simora/proof.py`,
  column in `docs/models.md`, `proof` in report.json; 34/34 models twin-checked); an MCP server (`simora mcp`,
  `docs/mcp.md`); JUnit output (`--junit`); GDB on QEMU and Renode (`--gdb PORT`, `docs/debugging.md`); Renode
  STM32 I2C v1 master (`SimoraStm32I2c`) so a read-address NACK reaches the firmware; ILI9341 spike with twins.
- `spikes/gpio-dht` short-start scenario: "DHT missing" can arrive in the same slice as the FAIL line, so step 2 matches
  old output (`new: false`); new twin with a DHT22 fails at step 1.
- GDB stepping on QEMU across time slices: the slice clock's pauses are no longer reported to GDB (they arrived as
  SIGINT and broke `next`); Ctrl-C between slices is answered; Simora resumes only a CPU it paused itself
  (patch 0001: `gdbstub/`, `simora_clock.c`). `checks/gdb_slices.py` covers it; `docs/debugging.md`. Renode under GDB runs free and Simora follows its clock
  (slice ends reached Renode's stub as stops); the same check passes on the BlackPill.
- Hardware checklists for the S3-04 parts (S3-04c): motor, stepper, fan4, ntc-stick, panel have `hwcheck.yaml`,
  a board `platformio.ini` and `sim/run.json`; `checks/hwcheck_sim.py` grades the simulated logs with Verino's
  hwcheck (5 pass, 3 twins fail). Ready for the A-12 kit.

## Open questions

- Name: Simora (chosen 2026-11-27, formerly Tezgah). Trademark and domain check (T-007) before the first publication; simora.dev in the schema $id values is a placeholder, not a registered domain.
- Repository visibility: the maintainer plans a private repository for Simora (2026-11-21, to decide later).
- Paid side: decide at the end of S2 with usage data (docs/s0-findings.md).
- Network flakiness (2026-11-20): explained and fixed: with icount sleep=off the guest's timeouts expired
  while the host started the forwarding helper; network boards now run sleep=on (docs/lessons.md).

## Blocked / needs the maintainer

- (none; downloads for S0 approved on 2026-11-20)
- S2-31: ESP32-S3 RMT transmitter in the patched QEMU (`simora_esp32s3_rmt.c`: 4 TX channels, 48-word blocks, wrap + TX_THR_EVENT ping-pong, SYS_CONF clock/dividers, exact-time level changes on GPIO matrix signals 81..84). `spikes/ws2812` now also runs on ESP32-S3 (3 LEDs, two frames) with a twin that fails at step 4. Not modelled: RX, carrier, loop/continuous mode, DMA.
- S2-32: ESP32-S3 ADC: `analog:` steps now work on QEMU esp32s3 (GPIO1..20). The runner sends "V <pin> <mV>" on the GPIO channel; the SENS model (`simora_esp32s3_sens.c`) reads SAR1/2_EN_PAD and SAR_ATTEN to turn it into a 12-bit code (full scale 950/1250/1750/3100 mV by attenuation; internal channels and undriven pins keep 2048 so the start-up calibration passes). `examples/analog` passes on esp32s3 with a twin. Not modelled: ADC2 arbiter, DIGI/DMA controller (added in S2-54), eFuse calibration.
- S2-33: GPS service (`services.gps`, `simora/services/gps.py`): an NMEA receiver on a UART that sends GGA and RMC sentences (valid checksums, virtual time, `every`, `fix`), logs the lines the firmware sends; step `gps: {lat, lon, alt, sats}` moves it, `expect: {gps: {received: regex}}` checks the firmware's commands. Verino `examples/buses` passes on BlackPill (SPI1 flash, USART2 GPS) and ESP32 (SPI3 flash, UART2 GPS) with twins. Not modelled: baud timing, cold start, other sentences, module acknowledgements.
- S2-34: ESP32 pulse counter in QEMU (`simora_esp32_pcnt.c`, 8 units x 2 channels, edge and level actions, limits/thresholds/zero events, pause and reset) plus the input side of the GPIO matrix (`GPIO_FUNCx_IN_SEL_CFG`, pin-change listeners in `esp32_gpio.c`). `examples/knob` passes on the ESP32 with a twin: five falling edges are counted and two detents of a quadrature encoder reach the app. Not modelled: the glitch filter (every edge counts), S3 PCNT (different GPIO matrix offsets), STM32 timer external-clock and encoder modes in Renode (its timer counts on its own clock, so the BlackPill knob scenario is not possible yet), LEDC on the classic ESP32 (duty not measured).
- S2-35: ESP32 8-bit DAC in QEMU: writes to RTC_IO PAD_DAC1/2 (code [26:19], XPD_DAC bit 18, force bit 10) become `D <pin> <mV> <ns>` events on the GPIO channel (GPIO25, GPIO26; 0..3300 mV). New expectation `dac: {pin, mv, min, max}` (last value, lowest and highest since the step began). `examples/dac` passes on the ESP32 with a twin. Not modelled: DAC cosine generator, DMA/I2S DAC, S2 DAC (no S2 machine).
- S2-36: STM32F4 ADC1 external trigger in Renode (`Stm32F4Adc.cs`): TIM2/TIM3 TRGO (EXTSEL 6/8) starts one conversion per timer period, read from the timer's CEN, PSC and ARR (`TimerHz` = the board's `timer_hz`); the DMA model already moved ADC1 DR in circular mode. 16-bit reads of DR added (the DMA reads with PSIZE 16). `examples/stream` passes on the BlackPill with a twin: 19979 samples/s at 20 kHz, mean follows the pin. Not modelled: other trigger sources, TRGO selection (Renode keeps no TIM CR2.MMS), scan mode; AnalogStream on the ESP32 (needs adc_continuous) and on other STM32 families.
- S2-37: ESP32-S3 pulse counter: the PCNT model takes an `s3` property (4 units, CNT 0x30, INT 0x40, STATUS 0x50, CTRL 0x60, GPIO matrix signals 33+4u) and the GPIO model's input matrix (`GPIO_FUNCx_IN_SEL_CFG` at 0x154) is mapped for the S3. `examples/knob` passes on the S3 with a twin. Glitch filter still not modelled.
- S2-38: LED PWM controller on the classic ESP32 in QEMU (`simora_esp32_ledc.c`, from the S3 model: 8 low-speed channels, 4 timers, APB or RTC8M clock, waveforms on the pins through matrix signals 79+). Verino's backend only uses low-speed mode. The pwm-hz spike (set_hz, tone) and `examples/knob` (LED duty) pass on the ESP32 with twins. Not modelled: high-speed channels, HPOINT, fades.
- S2-39: SAR ADC on the classic ESP32 in QEMU (`simora_esp32_sens.c`): `analog:` steps work on GPIO32..39 (ADC1) and GPIO0, 2, 4, 12..15, 25..27 (ADC2); full scale 1100/1500/2200/3900 mV for 0/2.5/6/11 dB (nominal, no eFuse calibration). `examples/analog` passes on the ESP32 with a twin: 1.65 V reads 1732 raw. Not modelled: the ADC2 arbiter, hall sensor, touch pads. Note: Verino's `read_mv()` without calibration assumes 3100 mV full scale on every chip, so on the classic ESP32 it shows 1311 mV for 1.65 V; the scenario records that as it is.
- S2-40: PCNT glitch filter (ESP32 and S3): with CONF0.FILTER_EN an edge counts only when its level holds for FILTER_THRES APB cycles (12.5 ns each); a second edge inside the window cancels both. Verino's 1 us filter drops a 200 ns glitch in the knob scenarios, while a 5 us pulse is counted.
- S2-41: two more device models, `ads1115` (4 channels, single-ended and differential, PGA ranges, single-shot with OS polling and continuous mode; comparator and ALERT not modelled) and `ina219` (shunt and bus registers, calibration, current and power equations, PGA clipping). Both read byte by byte as well as in blocks (QEMU's bus asks for one byte at a time). `spikes/i2c-meter` runs both drivers on BlackPill and ESP32 with twins.
- S2-42: models `mcp23017` (IOCON.BANK 0, IODIR/IPOL/OLAT/GPIO, pin levels from the `gpa`/`gpb` inputs; interrupts and INT pins not modelled) and `ds3231` (BCD time that runs with virtual time from the last write, OSF at power-up, temperature in 0.25 C steps; alarms, square wave and aging not modelled). Models now get the virtual clock as `self.now` before every slice. `spikes/i2c-io-rtc` runs both drivers on BlackPill and ESP32 with twins; the part name `rtc` is taken by Renode's own RTC, use `clock`.
- S2-43: Renode STM32 timers with encoder and external clock modes: `Stm32Timer.cs` (`SimoraStm32Timer`, a subclass of the stock timer that the generated platforms now use for every TIMx). While CEN is set, TI1/TI2 drive the counter in encoder modes 1..3 (direction from the other input, CCxP polarity) and in external clock mode 1 (TS TI1F_ED, TI1FP1, TI2FP2); the internal clock stops in those modes. Input filters, ETR, gated/reset/trigger modes and the update event on an externally counted wrap are not modelled. Verino `examples/knob` now runs on the BlackPill (counter 5 pulses, encoder 2 detents, LED 10 % at 1 kHz); `checks/verino_examples.py` accepts a twin without an "at step N" note.
- S2-44: AnalogStream on the STM32F1 (Blue Pill) in the simulator: `Stm32Adc.cs` (f1 layout) converts on every update event of TIM3 when CR2.EXTTRIG and EXTSEL = 100 (period from PSC/ARR, clock from `TimerHz`) and reads DR as 16 bit; `Stm32ChannelDma.cs` gets an `adc` parameter and asks when CR2.DMA and SR.EOC are set. `examples/stream` scenario for the F103 (20 000 samples/s, 1.65 V and 2.5 V) with twin. L4 and G0 triggers and DMA requests are not modelled.
- S2-45: models `sht3x` (single-shot commands, status word, CRC-8; conversion time, periodic mode, heater and alert not modelled) and `aht20` (calibration bit set by the initialise command, trigger and 7-byte frame with CRC; the 80 ms busy time is not modelled). `spikes/i2c-env` runs both drivers on BlackPill and ESP32 with twins.
- S2-46: models `bh1750` (power and measurement instructions, MTreg, one-time power-down), `ina226` (IDs, shunt and bus registers, calibration, current, power), `mcp4725` (fast and register writes, EEPROM with 25 ms busy time, 5-byte frame; a read starts a new frame after a write or a 0.5 ms pause) and `pca9685` (channel registers, PRE_SCALE writable only in SLEEP). `spikes/i2c-misc` runs the four drivers on BlackPill and ESP32; the DAC and PWM outputs are checked by the bytes written (`expect: i2c write`), not by a voltage. Not modelled: conversion and measurement times, INA226 alert, PCA9685 oscillator, restart, all-call, EXTCLK and OE.
- S2-47: models `pcf8574` (output latch ANDed with the pins the outside drives, input `pins`), `sht4x` (0xFD/0xF6/0xE0 measurements, serial number, CRC-8) and `scd4x` (periodic mode on the virtual clock: first sample 5 s after start, then every 5 s; data-ready status, read clears it, serial, stop). `spikes/i2c-air` runs the three drivers on BlackPill and ESP32 with twins that fail at step 11. Not modelled: SHT4x conversion time and heater, SCD4x low-power and single-shot modes, calibration, altitude, pressure, PCF8574 interrupt output.
- S2-48: models `lis2dw12` (WHO_AM_I 0x44, 14-bit left-justified output, 0.244 mg per digit at 2 g, DRDY cleared by reading OUT_Z_H) and `lsm6dso` (WHO_AM_I 0x6C, accelerometer and gyroscope with their own ODR, FS_XL and FS_G encodings as ST's driver reads them, XLDA and GDA cleared by their own Z high bytes, SW_RESET). `spikes/i2c-imu` runs both drivers on BlackPill and ESP32; twins fail at step 5. Like `lis3dh` the sample rate is not modelled (next sample at the next status read). Not modelled: interrupt pins, FIFO, tap, wake-up, free-fall, embedded functions, sensor hub, filters, temperature output.
- S2-49: models `max31855` (32-bit frame: 14-bit hot junction at 0.25 C, 12-bit cold junction at 0.0625 C, fault flag and the three fault bits from the input `fault`) and `max6675` (16-bit frame, 12-bit 0.25 C, open flag from the input `open`), both read-only SPI that shift the latched word out whatever MOSI carries. `spikes/spi-thermo` runs the two drivers on one SPI bus with two chip selects on BlackPill and ESP32; twins fail at step 7. With these every device driver in verino-drivers is at `sim` (`sensirion-i2c` is a shared library, not a device). Not modelled: the conversion and update times of both parts.
- S2-50: nightly CI. `.github/workflows/ci.yml` also runs on a schedule (02:17 UTC) and by hand; `checks/driver_evidence.py` (also in `checks/ci.sh` and the scenario job) fails when a driver at level `sim` names an example, scenario, `-fail` twin or model that does not exist. First run found ws2812 pointing at a missing example name (fixed in verino-drivers). The workflow has still not run anywhere: nothing is published.
- S2-51: AnalogStream on G0 and L4. `Stm32Adc.cs` l4/g0 layouts: ADSTART with CFGR.EXTEN != 0 arms the ADC; EXTSEL = TIM3_TRGO (L4 0100, G0 011) or TIM2_TRGO (L4 1011, G0 010) gives one conversion per update event (period from the timer's PSC and ARR, clock from `TimerHz`, as F1); ADSTP and ADDIS disarm. `Stm32ChannelDma.cs` new parameter `adc2` (L4 and G0 ADC: DR 0x40, CFGR.DMAEN and ISR.EOC), filled by `stm32gen.py`. Verino C-55; `examples/stream` passes on Nucleo-G071RB and Nucleo-L476RG (20 000 samples/s) with twins. Not modelled: other triggers, continuous and scan modes, overrun.
- S2-52: STM32F411RE platform data imported (`simora/chipdata/stm32/STM32F411RE.json`). Verino `timer`, `analog`, `knob`, `stream` and `weather` pass on the Nucleo-F411RE (USART2, LD2 on PA5, B1 on PC13) with twins. `timer/scenario-esp32s3` had a 20-tick window that failed on some boots (816 ticks at 2 s); widened to 750..849, the 1500-tick twin still fails.
- S2-53: board key `timer_hz_apb2` (generated STM32 platforms): timers at address 0x40010000 and up (APB2) get their own clock while `timer_hz` covers APB1. Verino `timer` now passes on the Nucleo-F446RE (APB1 50 MHz, APB2 100 MHz) with its twin.
- S2-54: ESP32-S3 continuous ADC in the patched QEMU (`simora_esp32s3_saradc.c`): APB_SARADC registers kept as written; while TIMER_EN and DMA_CONF.TRANS are set, one frame of EOF_NUM conversions per EOF_NUM x 2 x TIMER_TARGET cycles of the 5 MHz digital clock is written as type2 words (data, channel, unit) through GDMA channel ADC, values from the `analog:` levels with the pattern entry's attenuation (single, both and alternate unit modes). `esp_gdma.c` gets `esp_gdma_stream_in()` (continues at the next descriptor, raises IN_SUC_EOF) and `esp_gdma_stream_restart()`. Verino C-63: `examples/stream` passes on esp32s3 (20 000 samples/s) with a twin; patch file regenerated. Not modelled: filters, thresholds, ADC2 arbiter, per-sample level changes inside a frame (a frame carries the levels at its end), the classic ESP32 (I2S-based).
- S2-55: NXP i.MX RT1064 spike (`spikes/imxrt1064`): Renode 1.17's `platforms/boards/mimxrt1064_evk.repl` runs a RAM-linked bare-metal program built from the MCUXpresso SDK device header, startup file and linker script (mcux-sdk, BSD-3; `build.sh` needs `MCUX_SDK_DIR`). SysTick (the platform fixes it at 72 MHz) and LPUART1 work: "tick N" lines arrive exactly 1.000 s apart, twin fails at step 3. Also checked in the spike: GPIO1 output latch (DR; PSR does not follow it in Renode's model), GPT1 counts, ADC1 software conversion completes (COCO, value 0). Not tried: PWM, LPSPI (in the platform), LPI2C and eDMA (not in the platform, would need models), boot from FlexSPI flash. Next: Verino backend for the i.MX RT (see the evaluation in the chat of 2026-11-28: no PlatformIO framework for the SDK, the platform offers Zephyr and Mbed only).
- S2-56: i.MX RT GPIO interrupts in Renode: the platform leaves the combined GPIO IRQs unwired, so the engine adds a repl wiring gpio1..5 to NVIC 80..89 for imxrt platforms; pin names `GPIOn_IOmm` accept a leading zero. Verino `button` on mimxrt1064_evk passes (press toggles GPIO1_IO09, release ignored) with a twin.
- S2-57: services on i.MX RT boards: the serial services (gps, modbus) connect to `lpuartN` when `board.uart` is an LPUART; the check refuses the console LPUART. Verino `gps` example passes on mimxrt1064_evk (LPUART2 talks to the GPS model, RX by interrupt) with a twin.
- S2-58: analog inputs on i.MX RT boards: `analog: {GPIO1_IO27: 1.65}` drives Renode's `IMXRT_ADC` (`SetVoltage <microvolts> <channel>` on `sysbus.adc1` or `adc2`). The pad to channel table `IMXRT_ADC` in `engines/renode.py` is from the Teensy 4 core (RT1062) and is NOT verified against the RT1064 reference manual; fix it there and in Verino's `mcuxpresso.cpp` together if a real board disagrees. Verino `pot` example passes on mimxrt1064_evk with a twin.
- S2-59: SPI parts on i.MX RT boards: bus names `lpspi1`..`lpspi4` (schema, check and runner accept them); the engine registers `SimoraSocketSPI` on the LPSPI with chip-select number 0 (`@ lpspi1 0`, the LPSPI registers children by address; the real chip selects are the GPIO lines as on STM32). `spikes/spi-thermo` runs MAX31855 and MAX6675 on `lpspi1` of the MIMXRT1064-EVK with a twin. Finding: Renode's `IMXRT_GPIO` did not report chip-select changes to the connected lines when the firmware wrote `DR_SET`/`DR_CLEAR`; writes to `DR` do, so the Verino backend drives CS through `DR`.
- S2-60: I2C parts on i.MX RT boards. Renode 1.17 has no LPI2C, so `engines/ImxrtLpi2c.cs` is a Simora master model (`I2C.SimoraImxrtLpi2c`, LPI2C1..4 at 0x403F0000 + 0x4000 n, IRQs 28..31, added by the engine for imxrt platforms): MCR, MSR (TDF, RDF, EPF, SDF, NDF, MBF, BBF), MFSR, MTDR command FIFO (transmit, receive, discard, STOP, START), MRDR; children register by 7-bit address and get Write on the next START, receive or STOP and Read per receive command. Part buses `lpi2c1`..`lpi2c4`. An unanswered address sets NDF. Verino `weather` (BME280 + SSD1306 over I2C, button, LED) passes on mimxrt1064_evk with a twin. Not modelled: timing, clock stretching, arbitration, 10-bit and high-speed, DMA, slave mode, FIFO depth and watermarks.
- S2-61: PWM on i.MX RT boards. Renode's `IMXRT_PWM` is a register stub, so `engines/ImxrtFlexPwm.cs` (`Timers.SimoraImxrtFlexPwm`, replaces `pwm1..4`) models FlexPWM: per submodule a periodic timer (bus clock >> PRSC, VAL1-INIT+1 counts) sets channels A (VAL2..VAL3) and B (VAL4..VAL5) high and a one-shot timer drops them; RUN and OUTEN gate the outputs. Pins come from `IMXRT_PWM` in `renode.py`. Verino `analog` passes on mimxrt1064_evk with a twin. Not modelled: dead time, fault inputs, force/mask, capture, DMA, interrupts, complementary and PWM_X outputs.
- S2-62: WDOG1 and reset reason on i.MX RT boards. Renode has WDOG1..3 as a ticker stub and SRC only as a tag, so `engines/ImxrtWdog.cs` adds `SimoraImxrtWdog` (WDOG1: WCR WT/WDE, WSR 0x5555/0xAAAA, (WT+1) x 0.5 s, then machine reset) and `SimoraImxrtSrc` (SRSR: power-on bit 0, SCB AIRCR.SYSRESETREQ bit 1 through an NVIC hook, WDOG bit 4; write-1-to-clear, survives resets). Verino `watchdog` passes on mimxrt1064_evk with a twin. Not modelled: the pre-reset interrupt, WDOG2, RTWDOG (WDOG3), WCR write-once rules.
- S2-63: the I2C driver spikes on the MIMXRT1064-EVK (Renode, LPI2C1 on GPIO1_IO17/16): oled (ssd1306), i2c-env (sht3x, aht20), i2c-air (pcf8574, sht4x, scd4x), i2c-imu (lis2dw12, lsm6dso), i2c-io-rtc (mcp23017, ds3231), i2c-meter (ads1115, ina219), i2c-misc (bh1750, ina226, mcp4725, pca9685) each pass with a failing twin; with spi-thermo, `spi` (w25q32 + mcp3008, CS on GPIO1_IO04/05) and `accel` (lis3dh, INT1 on GPIO1_IO03) that is 20 of the 22 device drivers, plus bme280 and ssd1306 through Verino's `weather`, on a third chip family. Only ws2812 (needs a timed one-wire output) is left. i2c-io-rtc got a 1 ms `delay_ms` in its loop: the sim LPI2C costs no virtual time, so the unpaced loop ran about a hundred thousand transactions per virtual second and the run took minutes.
- S2-64: CAN on i.MX RT boards. Renode has no FlexCAN, so `engines/ImxrtFlexCan.cs` (`CAN.SimoraImxrtFlexCan`, ICAN, CAN1 0x401D0000 IRQ 36, CAN2 0x401D4000 IRQ 37, added by the engine for imxrt platforms) lets CanBridge.cs attach: MCR (MDIS, HALT, FRZ, SOFTRST with LPMACK, FRZACK, NOTRDY derived), RXMGMASK, IMASK1/IFLAG1 with the interrupt; a transmit buffer (code 0xC) sends at once and is acknowledged; a received frame goes to the first matching receive buffer (EMPTY, FULL or OVERRUN) under the global mask. Verino `can` passes on mimxrt1064_evk with a twin. Not modelled: bit timing and bus errors, Rx FIFO, RXIMR, remote-frame answers, time stamps, CAN FD, IFLAG2.
- S2-65: UART pacing on Renode STM32 boards. Renode derives the baud rate of `UART.STM32_UART` from BRR and a `frequency` that defaults to 8 MHz, so a 9600 baud service stream on a firmware running its APB at 100 MHz arrived at 767 baud (12.7 ms a byte) and fell ever further behind (a GPS fix took 1.8 s; the F446RE only just kept up at 6.5 ms a byte). `uart_clock()` in `engines/renode.py` gives every `STM32_UART` `frequency` = board key `uart_hz`, else `systick_hz`, else 180 MHz (a slower APB only makes the baud rate Renode uses higher). Checked: Verino `buses` (blackpill, F103, F401, F411, F446, G071, L476) and `modbus` (blackpill, F103, F401, G071, L476) pass.
- S2-66: ESP32-C3 (RISC-V) on QEMU. Espressif's fork has an `esp32c3` machine in `qemu-system-riscv32` (separate build dir `build-riscv`, built by `engines/qemu-build.sh`; export `QEMU_RISCV32`). `qemu-patches/0002-simora-esp32c3.patch` compiles `simora_clock.c` for the C3 and starts the run control in `esp32c3.c`; `qemu.py` knows the chip (bootloader at 0x0, 4 MB flash, esptool `--chip esp32c3`) and `runner.py` picks `QEMU_RISCV32` for `machine: esp32c3`. What works: run control in exact slices (`-icount`), UART, flash, and the GPIO pin channel with interrupts (the C3's GPIO is the ESP32 model with the S3 register layout: `regs` and `s3` are set in `esp32c3.c`, and its IRQ goes to the interrupt matrix, which QEMU left open). I2C0 too: the C3 machine had no I2C controller, so `esp32c3.c` instantiates the ESP32 model in S3 mode (same 8 command registers and opcodes) at 0x60013000, IRQ `ETS_I2C_EXT0`, with the bridge slaves per `simora-i2c0-<addr>` chardev (bus `i2c0` in scenarios; the pins are not routed, any SDA/SCL pair works). GP-SPI2 too: the S3's GP-SPI model (`simora_esp32s3_gpspi.c`, same register block, GDMA from the C3's) at 0x60024000, IRQ `ETS_SPI2`, chardev `simora-spi2-<cs pins>` (bus `spi2` in scenarios; the C3 has no SPI3). LEDC too: the S3's LEDC model (`simora_esp32s3_ledc.c`, same register block, 6 of its 8 channels in use) at 0x60019000, IRQ `ETS_LEDC`; the model's matrix signal of channel 0 is now a variable (`tz_esp32s3_ledc_sig_out0`, 73 on the S3, 45 on the C3). TWAI too: Espressif's C3 TWAI model gets the `canbus` link from `SIMORA_CAN_PORT` (`simora_can.c`, as on the S3); Verino `can` passes on the C3 with a twin (`boards/esp32c3`, TX GPIO4, RX GPIO5). RMT too: the S3's RMT model with the C3's register layout (`tz_esp32c3_rmt_create`: 2 TX channels, RAM at 0x400, CONF0 at 0x10, INT at 0x38..0x44, TX_LIM 0x58, SYS_CONF 0x68, matrix signal 51, RC_FAST 20 MHz, IRQ `ETS_RMT`); the `ws2812` spike passes on the C3 (LED on GPIO6) with the ping-pong refill, and still on the S3. ADC too (one-shot): `simora_esp32c3_saradc.c` models APB_SARADC's ONETIME_SAMPLE, DATA_STATUS and INT_RAW/CLR; ADC1 channel n is GPIO n (0..4), ADC2 channel 0 is GPIO5, 12 dB = 0..2500 mV, values from the `analog:` levels (`check.py` knows the C3 pins). Verino `analog` passes on the C3 with a twin (the mV figure comes from ESP-IDF's curve fitting on QEMU's blank eFuse, so the scenario checks raw value and duty). Continuous ADC too (`adc_continuous`, `stream`): the same file also does what `simora_esp32s3_saradc.c` does for the S3, with the C3 layout (DMA_CONF 0x50, one pattern table of 6-bit entries with a unit bit, 5 MHz digital clock, GDMA ADC channel); a frame carries the levels at its end. Verino `stream` passes on the C3 (20 032 samples/s) with a twin, and still on the S3 and the BlackPill. Not modelled: filters, thresholds, the ADC2 arbiter. ESP-IDF's W5500 driver works on the C3 too (hardware chip select): the C3 machine now keeps IO_MUX writes in RAM (as the S3 one) and the GP-SPI bridge knows the C3's FSPICS0 matrix signal (68) and IO_MUX function (2) via `tz_gpspi_c3`; Verino `net_time` and `net_mqtt` pass on the C3 (env `esp32c3_w5500_sim`, W5500 on SPI2: SCK 6, MOSI 7, MISO 2, CS 10) with twins. `spikes/pwm-hz` passes on the C3 (and still on the S3). RTC sleep too (`esp32c3_rtc_cntl.c`, `esp32c3_clk.c`, `esp_timg.c`): SLP_TIMER alarm on the 136 kHz RTC slow clock (TIME_UPDATE/TIME_LOW/HIGH latch), light sleep ends with SLP_WAKEUP in INT_RAW, deep sleep (DG_WRAP_PD_EN) resets the chip with reason DSLEEP, SLP_WAKEUP_CAUSE reports timer (BIT3) or GPIO (BIT2); pin wake: light sleep from the GPIO matrix wake-up setting, deep sleep from RTC_CNTL GPIO_WAKEUP (pins 0..5, level types 4/5); the TIMG watchdogs are paused while asleep (IDF does not stop them on the C3). Verino `sleep` passes on the C3 (timer and button scenarios, with twins). Verino `buses` (W25Q32 on SPI2, GPS on UART1; `boards/esp32c3`) and `timer` (LED pin measured: 1 Hz, 50 %), `button` (edge interrupts) and `weather` (BME280 + SSD1306 on I2C0, button page flip; board folder `boards/esp32c3`, pins GPIO4/5) pass on the C3 with twins.

## 2026-12-02..05 (moved from STATUS.md on 2026-12-06)

- Full regression after S3-10 (2026-12-05): every Verino example and spike pair passes with its twin; hwcheck_sim
  13/13 with twins. Found: the BlackPill ILI9341 scenario had no one-line build command (now added).
- S3-10d (2026-12-04): analog multiplexers `amux16`/`amux8` (QEMU patch 0009, Renode PinParts.cs), eval
  `amux-scan`, `spikes/amux` 10/10; S3-10 complete.
- S3-10e (2026-12-04): model lines (INT) changed during a bus transfer reach the pin on the same bus cycle
  (QEMU patch 0008, Renode SocketI2C/SocketSPI): no 50 ms slice delay for interrupt outputs any more.
- S3-10c (2026-12-04): MCP23008, MCP23S17 (SPI), PCA9555/TCA9555 models and drivers, eval task `spi-expander`.
- S3-10b (2026-12-04): TCA9548A model, parts behind it by channel (`simora/i2cmux.py`), write-address NACK in
  the bridges (QEMU patch 0007, Renode STM32 v1 controller), eval task `two-sensors-mux`, `spikes/i2c-mux` 10/10;
  verino-drivers `tca9548a`.
- S3-10a (2026-12-04): simple parts on PCF8574/MCP23017/PCA9685 pins (`on: "io.GPA0"`), INT lines in both
  expander models (0.2.0) and `int: true` to wire them, eval task `expander-int` (check `i2c_quiet`),
  `spikes/expander-int` 9/9 with a twin; verino-drivers `mcp23017` interrupt API.

- S3-04 visual parts, QEMU slice-clock drift fix, eval round 15 (Sonnet 7/7).
- S3-08: proof tiers, MCP server, JUnit, GDB on both engines (QEMU: slice pauses hidden from GDB in patch 0001;
  Renode: runs free under GDB and Simora follows its clock), `checks/gdb_slices.py`.
- S3-04c: hardware checklists for the new parts; S3-09 planned from the Velxio review.
- S3-09a: voltmeter (`probe`/`meter`, `simora/probe.py`) and volt rows in the capture (oscilloscope).
- S3-09b: parts and wiring list (`simora bom`, page buttons, MCP `simora_bom`); WIRING.md in the hardware spikes.
- S3-09c: 74HC595 part (`simora/shiftreg.py`), eval task `shift-digit`, `spikes/shift595`; fixed `simora eval` with a relative `--out`.
- i.MX RT PIT model (`engines/ImxrtPit.cs`, board key `pit_hz`): Verino's `stream` on the MIMXRT1064-EVK, 20000
  samples/s with a twin (Verino change note 0021); round 16 (Sonnet 1/1 on shift-digit).
- Renode idle cost (S3-02): AdvanceImmediately on by default; an idle BlackPill 1.59 -> 0.32 CPU s per virtual second,
  live OLED session lag 1.8 -> 0.2 s; full Renode regression passes. `checks/verino_examples.py` pairs lenient and
  second twins and rebuilds `simora build` firmware from the scenario's own line every run.
- 74HC165 part (`shift165`, QEMU patch 0005, PinParts.cs), eval task `shift-in`, `spikes/shift165` (2026-12-04);
  keypad part (4x4/4x3, patch 0006), eval `keypad-keys`, `spikes/keypad`; both spikes run the new
  verino-drivers `keypad` and `hc165`; buttons and keypad columns use Verino's
  new solver role `input_pull` (never ESP32 GPIO34-39, which have no pull resistors); multiplexed 4-digit display
  (`sevenseg4`), eval `mux-counter`, `spikes/mux4`; eval round 18 (Sonnet 2/2), part_input rejects wrong names;
- Full regression after the day's engine changes (2026-12-04, `checks/verino_examples.py --slim`): 188 pairs of
  Verino's examples and 111 of the spikes pass, every twin at its step; hwcheck_sim 10/10 with the 3 twins.
  TM1637 ACK answered on both engines (patch 0004).
- TM1637 display part (`simora/tm1637.py`, decoded from CLK/DIO like the 74HC595; the module's pull-ups driven),
  eval task `tm-counter` (broken twin: no ACK clock), `spikes/tm1637` (on the new verino-drivers `tm1637`); works
  on QEMU (C3) and Renode (BlackPill).
- HX711 load-cell ADC model (`models/hx711.py`; engine side in QEMU patch 0003 and `PinParts.cs`): 24 bits on
  PD_SCK, gain 128/32/64 by pulse count, power-down reset, 10/80 samples/s with settling; `spikes/gpio-scale` on
  ESP32, C3 and BlackPill with twins (through the new verino-drivers `hx711` driver), eval task `kitchen-scale`.
  `qemu-build.sh` applies new patches to old trees; spike scenarios name their `simora build --base` line.

# STATUS.md as it stood on 2026-12-06 (before the restructure)


- **Stage:** S3 (product groundwork, local only). S0-S2 done; S3-00, -01, -03, -08, -10, -11 done; S3-02, -04,
  -04c, -05, -12 in progress; S3-06/-07 deferred (Simora stays unpublished for now, decided 2026-12-03).
- **Next task:** S3-05 web MVP items (the LTE box in the browser check); S3-12b waits for the EG91xN SSL note.
- **Last updated:** 2026-12-06

Keep this file short (it is read at every session start). Per-stage detail goes to `tools/report.py add` and
the plan; the long history up to 2026-12-03 is in `docs/status-history.md`.

### What works (summary)

- **Engines:** Espressif QEMU with Simora's patches (`simora/engines/qemu-patches/`, ESP32, ESP32-S3, ESP32-C3;
  exact run control, GDB stepping across slices) and Renode 1.17 with Simora's C# models (STM32 platforms
  generated from stm32-data: F103, F401, F405, F411, F446, G071, G0B1, L476; i.MX RT1064 EVK; F767, L151).
- **Scenarios:** YAML with steps and expectations, every passing scenario has a failing twin; `simora run`,
  `report.json` with a `proof` block, JUnit, `--gdb PORT`. Regression set (`checks/ci.sh`): 365 scenario files
  of Verino's examples (187 of them twins, 12 machines/platforms) and 262 in the 37 spikes.
- **Buses and peripherals:** I2C, SPI, UART services (GPS, Modbus RTU, Quectel LTE modem), CAN, Ethernet (QEMU open_eth, W5500),
  Wi-Fi code over Ethernet and BLE as NimBLE over UART HCI (`docs/network.md`), ESP-NOW, GPIO, ADC, DAC, PWM,
  RMT/WS2812, PCNT, timers, DMA, flash, sleep and watchdogs on every family.
- **Models:** 40 device models (`docs/models.md`, generated; all twin-checked on both engines, none
  hardware-compared yet). Strict datasheet timing by default (`lenient: true` turns it off).
- **Workbench:** `simora app` (code, parts, build, live session, assistant), `simora serve` (WebSocket live
  protocol, `docs/live-protocol.md`), visual parts (motors, steppers, fans, tank, room, joystick, encoder,
  7-segment, 4-digit multiplexed, NTC, 74HC595, 74HC165, TM1637, keypad, analog multiplexer, parts on I/O expander pins), logic analyzer, voltmeter, parts and wiring list (`simora bom`), `simora mcp` (`docs/mcp.md`), `simora tool` for external agents.
- **Assistant evaluations:** 45 tasks (`simora/evals/`), `simora eval [--selftest] [--junit]`, `simora subeval`
  for coding subagents, rounds up to 25 in `docs/evals/`; combined report (Turkish): https://claude.ai/artifact/YP4AbhWr8rKKBm39ZffMpF. Default model
  Haiku 5.5; Sonnet 5.5 runs locally as a subagent.
- **Hardware path:** `hwcheck.yaml` in 23 spikes for Verino's `tools/hwcheck.py`; `checks/hwcheck_sim.py` grades
  the simulated log of thirteen of them (motor, stepper, fan4, ntc-stick, panel, shift595, tm1637, shift165, keypad, mux4, expander-int, i2c-mux, amux) with twins; each has a WIRING.md. Runs on boards wait
  for the A-12 kit.

### Recent (2026-12-05..06)

- S3-11 complete (2026-12-05): Quectel LTE modem model (`services/cellmodem.py`, `docs/modem.md`) for the EG91xN
  (EG915N) and EC200U families: AT basics, SIM, registration, PDP, TCP sockets, DNS, the modem's MQTT client,
  URCs, coverage loss and silently dropped connections (`drop_flows`); verino-drivers `quectel`; workbench
  modem (from an app's `Quectel` object), LTE box and `modem_set`; eval tasks `lte-telemetry`, `lte-silent`.
  Sources: the EG91xN AT manual V1.5, TCP/IP note V1.5 (maintainer's account, not committed) and MQTT note
  V1.4, and the EC200U TCP/IP, MQTT and SSL notes.
- S3-12a (2026-12-05): TLS in the model (QSSL*, MQTT over TLS, certificates by path) and in `quectel` 0.4.0.
- `spikes/cellular` (`check.sh`): HTTP, MQTT and TLS pairs; HTTP and MQTT on the ESP32 and the BlackPill, TLS on
  the BlackPill; each scenario also passes against the other modem family (2026-12-06).
- Eval rounds 19-25: `simora subeval brief|grade` (local subagents), per-task `hide_params`, every build's source
  kept. Sonnet 5.5 and Haiku 5.5 pass every task so far; differences are in effort only. Leaks found and closed:
  tool parameters (r21), the work folder's name (r22), a driver header (r24, not counted).
- Contact bounce for buttons on both engines (`press` with `bounce_ms`), eval task `bounce-counter`.

### Known limits (open, not blocked)

- QEMU: no Wi-Fi/BT radio (radio-level behaviour such as reconnects and provisioning is not tested); S3 RMT RX,
  ADC2 arbiter, eFuse ADC calibration not modelled.
- Renode: fan tachometer not on Renode; its GDB stub sends one unasked `S05` at start and answers the first step
  after Ctrl-C twice. Firmware built before Verino's WFI delay_ms (2026-12-01) busy-waits; `pio run` picks the change up, and checks/verino_examples.py rebuilds `simora build` firmware itself.
- Keypads model no bounce or ghosting; the multiplexed display does not judge flicker (it reports the refresh
  rate); the 74HC595 does
  not model OE/SRCLR as pins, setup/hold times or QH' cascading. The TM1637's key scan is not modelled (its ACK is
  answered on both engines: QEMU patch 0004, PinParts.cs).
- i.MX RT: the ADC pad-to-channel table comes from the Teensy 4 core (RT1062), not verified for the RT1064
  (`IMXRT_ADC` in `engines/renode.py` and Verino's `mcuxpresso.cpp`); ws2812 not on the RT.
- Modem model: from Quectel's notes and the maintainer's EC200U firmware, not from a board. The EG91xN SSL and
  GNSS notes are not public (asked for); open question for a board: does QIACT work after pdpdeact without
  QIDEACT (round 23)?
- Nothing hardware-compared yet (Verino A-12).

### Open questions

- Name Simora (chosen 2026-11-27): trademark and domain check (T-007) before any publication; `simora.dev` in
  the schemas is a placeholder.
- Repository visibility (private planned) and the paid side: decide when publishing comes back.

### Blocked / needs the maintainer

- EG91xN SSL and GNSS application notes (from Quectel support), `OPENROUTER_API_KEY` in the environment for
  GLM-5.3, a board run of the modem (EC200U on the PMS hardware).
