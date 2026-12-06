# Status

- **Stage:** S3 (product groundwork, local only). S0-S2 done; S3-00, -01, -03, -08, -10, -11 done; S3-02, -04,
  -04c, -05, -12 in progress; S3-06/-07 deferred (Simora stays unpublished for now, decided 2026-12-03).
- **Next task:** S3-05 web MVP items (the LTE box in the browser check); S3-12b waits for the EG91xN SSL note.
- **Last updated:** 2026-12-06

Keep this file short (it is read at every session start). Per-stage detail goes to `tools/report.py add` and
the plan; the long history up to 2026-12-03 is in `docs/status-history.md`.

## What works (summary)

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

## Recent (2026-12-05..06)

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
- Modem model: from Quectel's notes and the maintainer's EC200U firmware, not from a board. The EG91xN SSL and
  GNSS notes are not public (asked for); open question for a board: does QIACT work after pdpdeact without
  QIDEACT (round 23)?
- Nothing hardware-compared yet (Verino A-12).

## Open questions

- Name Simora (chosen 2026-11-27): trademark and domain check (T-007) before any publication; `simora.dev` in
  the schemas is a placeholder.
- Repository visibility (private planned) and the paid side: decide when publishing comes back.

## Blocked / needs the maintainer

- EG91xN SSL and GNSS application notes (from Quectel support), `OPENROUTER_API_KEY` in the environment for
  GLM-5.3, a board run of the modem (EC200U on the PMS hardware).
