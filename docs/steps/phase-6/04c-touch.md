# phase-6/04c — Touch controller

**Goal:** driver, model, scenario with twin and workbench part for one touch controller with a public datasheet
(first candidate: the resistive XPT2046 on SPI, sold with the ILI9341 displays the `tft` driver already covers).

**Scope:** position with averaging and calibration, pressed or not, the PENIRQ line. On the page a click on the display
is the touch. Strict timing: conversions follow the clock count of the datasheet.

**Done when:** `sim` on Xtensa, RISC-V, F4 and two more STM32 families, with failing twins; a click on the workbench
display reaches the firmware.

**Out of scope:** capacitive controllers whose register map is not public, gestures.
