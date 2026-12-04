# Status

- **Stage:** S3 (product groundwork, local only). S0-S2 done; S3-00, -01, -03, -08 done; S3-02, -04, -04c, -05 in
  progress; S3-06/-07 deferred (Simora stays unpublished for now, decided 2026-12-03).
- **Next task:** none open in the current scope (S3-10 done 2026-12-04); S3-02/-04/-05 stay open-ended, S3-06/-07 deferred.
- **Last updated:** 2026-12-05

Keep this file short (it is read at every session start). Per-stage detail goes to `tools/report.py add` and
the plan; the long history up to 2026-12-03 is in `docs/status-history.md`.

## What works (summary)

- **Engines:** Espressif QEMU with Simora's patches (`simora/engines/qemu-patches/`, ESP32, ESP32-S3, ESP32-C3;
  exact run control, GDB stepping across slices) and Renode 1.17 with Simora's C# models (STM32 platforms
  generated from stm32-data: F103, F401, F405, F411, F446, G071, G0B1, L476; i.MX RT1064 EVK; F767, L151).
- **Scenarios:** YAML with steps and expectations, every passing scenario has a failing twin; `simora run`,
  `report.json` with a `proof` block, JUnit, `--gdb PORT`. Regression set (`checks/ci.sh`): 365 scenario files
  of Verino's examples (187 of them twins, 12 machines/platforms) and 262 in the 37 spikes.
- **Buses and peripherals:** I2C, SPI, UART services (GPS, Modbus RTU), CAN, Ethernet (QEMU open_eth, W5500),
  Wi-Fi code over Ethernet and BLE as NimBLE over UART HCI (`docs/network.md`), ESP-NOW, GPIO, ADC, DAC, PWM,
  RMT/WS2812, PCNT, timers, DMA, flash, sleep and watchdogs on every family.
- **Models:** 40 device models (`docs/models.md`, generated; all twin-checked on both engines, none
  hardware-compared yet). Strict datasheet timing by default (`lenient: true` turns it off).
- **Workbench:** `simora app` (code, parts, build, live session, assistant), `simora serve` (WebSocket live
  protocol, `docs/live-protocol.md`), visual parts (motors, steppers, fans, tank, room, joystick, encoder,
  7-segment, 4-digit multiplexed, NTC, 74HC595, 74HC165, TM1637, keypad, analog multiplexer, parts on I/O expander pins), logic analyzer, voltmeter, parts and wiring list (`simora bom`), `simora mcp` (`docs/mcp.md`), `simora tool` for external agents.
- **Assistant evaluations:** 40 tasks (`simora/evals/`), `simora eval [--selftest] [--junit]`, 18 rounds in
  `docs/evals/`; combined report (Turkish): https://claude.ai/artifact/YP4AbhWr8rKKBm39ZffMpF. Default model
  Haiku 5.5; Sonnet 5.5 runs locally as a subagent.
- **Hardware path:** `hwcheck.yaml` in 23 spikes for Verino's `tools/hwcheck.py`; `checks/hwcheck_sim.py` grades
  the simulated log of thirteen of them (motor, stepper, fan4, ntc-stick, panel, shift595, tm1637, shift165, keypad, mux4, expander-int, i2c-mux, amux) with twins; each has a WIRING.md. Runs on boards wait
  for the A-12 kit.

## Recent (2026-12-02..05)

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

## Known limits (open, not blocked)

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
- Nothing hardware-compared yet (Verino A-12).

## Open questions

- Name Simora (chosen 2026-11-27): trademark and domain check (T-007) before any publication; `simora.dev` in
  the schemas is a placeholder.
- Repository visibility (private planned) and the paid side: decide when publishing comes back.

## Blocked / needs the maintainer

- None.
