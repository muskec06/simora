# Phase 49 / 03 — A sensor that is read too early says so

**Goal:** a DS18B20 read before its conversion is over gives the old value as the real part does (85 C after power-up), and the report names the cause.

**To do**
- The model says what it knows ("read 400 ms after the start, 750 ms are needed"), in strict and in `timing: warn` runs (T-016, T-061); look which other converters keep silent.
- Scenarios with twins on one board of each engine.

**Done when:** the failure's hint names the missing wait for every converter that answers with an old value.

**Out of scope:** new parts.
