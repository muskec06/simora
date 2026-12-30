# Phase 37 / 02 — The pin solver reads the drivers

**To do** (verino, then simora)
- `devices:` in verino.yaml (`{name, driver, bus}`) is enough: the solver adds the driver's `pins` under `<device>_<pin>`, so two of one driver keep their names
  apart; one shared bus by default. A pin written in the brief wins; briefs without `devices` give the same bytes as before.
- A driver whose `platforms` lack the board's family stops the solver with a sentence, before any build.
- pins.h ends with the set-up lines as comments (`//   vr::Pin led{pins::LED, vr::Output};`), role and mode taken from the brief.
- Simora: a test holds the model's `lines` against the driver's `pins`, so the workbench and the manifest cannot drift.

**Done when:** a brief with drivers and no pin list solves on an ESP32, an STM32, the nRF52840 and the M032; the commented lines compile when copied; ws2812 on an STM32 is refused.
