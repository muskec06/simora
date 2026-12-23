# phase-6/04c — Touch controller

**Goal:** driver, model, scenario with twin and workbench part for one touch controller with a public datasheet
(first candidate: the resistive XPT2046 on SPI, sold with the ILI9341 displays the `tft` driver already covers).

**Scope:** position with averaging and calibration, pressed or not, the PENIRQ line. On the page a click on the display
is the touch. Strict timing: conversions follow the clock count of the datasheet.

**Done when:** `sim` on Xtensa, RISC-V, F4 and two more STM32 families, with failing twins; a click on the workbench
display reaches the firmware.

**Result:** driver `xpt2046` (three-point calibration, middle 3 of 5 samples per axis, pressure before and after), model
xpt2046 (serial interface bit by bit, resistive panel with contact resistance, PENIRQ low during measurements),
spikes/touch on seven boards with twins, task touch-lamp, `pixel` check for tasks. The page: press on the display, or on a
pad in the parts rack. Found on the way: colour displays were offered in the workbench but their D/C pin was never wired;
now it is. The panel's plate values are assumed (the data sheet has none), the panel's settling time is not modelled.

**Out of scope:** capacitive controllers whose register map is not public, gestures.
