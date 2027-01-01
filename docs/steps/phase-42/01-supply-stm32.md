# Phase 42 / 01 — The supply falls on the STM32

The step `supply` works on the M031 only. A battery device on an STM32 saves its state when the PVD tells of a falling supply, and a brown-out reset is a reason of its own for a start.

**To do** (simora)
- `supply` on the STM32 families: the programmable voltage detector (flag, EXTI line 16, both edges), the power-down and brown-out resets with their flags in RCC, VREFINT read against the supply.
- Levels from each family's data sheet; what a family does not have is an error in `simora check`.

**Done when:** a firmware that stores a counter at the PVD's interrupt keeps it on the BlackPill and a G0, L4 and F7 board, and its twin without the detector loses it.
**Out of scope:** option bytes that set the BOR level, the H7's other detectors, slow ramps.
