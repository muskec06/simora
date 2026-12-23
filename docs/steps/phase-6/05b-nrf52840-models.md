# Phase 6 / 05b — nRF52840: bus, flash and power models

**Goal:** what a Verino backend needs from Renode is there before it is written.

**To do** (docs/nrf52840.md, "Missing")
- One C# model for units 0 and 1 (TWIM and SPIM, chosen by ENABLE) with bit times; SPIM2 and 3 from the same code.
- NVMC, POWER (RESETREAS, GPREGRET, System OFF with pin wake), FICR values, GPIOTE's first edge.
- spikes/nrf52840: the closed "gap" lines become "ok".

**Done when:** the probe scenario passes with these lines "ok", its twin fails.

**Out of scope:** SAADC, PWM, QSPI, USB, BLE; Verino.

**Result (2026-12-23):** done. NrfSerial.cs (four units: TWI, TWIM, SPI, SPIM) and NrfPower.cs (POWER with CLOCK, NVMC, FICR,
UICR), loaded for `nrf52840.repl`. Open "gap" lines: SAADC, PWM, TEMP, QSPI. Limits: docs/nrf52840.md.
