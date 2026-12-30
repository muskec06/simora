# Phase 37 / 01 — What a driver needs, told by its manifest

From the owner's draft "Yetenek (efekt) katmanı" (2026-12-30), cut down by T-057. No C++ changes.

**To do** (verino: change note 0038; verino-drivers: 48 manifests)
- `uses` in library.json (section `verino`), written by the tool only: the Core surfaces the driver's own source touches (`i2c`, `spi`, `uart`, `pin`,
  `delay`, `clock`, `irq.mask`, `log`), `requires` followed; an Arduino-based driver gets `arduino`. Symbol table in one place; an unknown `vr::` name fails.
- `pins`, written by hand with the roles of tools/pins.py, `optional: true` where the constructor has `kNoPin`: `{busy: input, dio1: input, reset: output}`;
  SPI drivers name `cs`. `drivers.py check` compares the count with the constructor's `PinId` parameters.
- `drivers.py needs REPO` writes, `check` refuses an old or missing block, `index.json` and `info` show both.

**Measured before the plan:** 19 of 48 drivers take pins; `delay_ms` 18, `delay_us` 15, `Pin` 10, `millis` 11, `NoIrq` 3.
**Out of scope:** a table of what each backend implements: every surface the drivers use exists in every backend, `platforms` already names the one exception (ws2812).
**Done when:** `check` is green on 48 drivers and each rule has a test that breaks it.
