# Phase 46 / 01 — Timing in the workbench: told, not fatal

**Why:** the workbench always runs parts strictly (T-016) and has no way to say otherwise; `board.lenient` is for scenario files only. A beginner whose driver reads 2 ms too early sees a dead sensor.

**To do** (simora)
- A third way next to strict and lenient, `timing: warn`: the part answers as if the time had passed, and one line says what a real part would do ("rh was read 3 ms before its conversion ends; a real SHT3x does not answer").
- A switch in the workbench (strict, warn, off), kept in the project file. Scenarios and CI stay strict.
- Pins, clocks, chip selects and bus speeds of the chip's setup keep failing: those are wrong firmware, not time.

**Open (owner):** what the workbench starts with. Proposed: warn.

**Done when:** a driver without its wait works with a warning on the page, and fails in strict; a right driver has no warning in either.
