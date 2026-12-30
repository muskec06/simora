# Phase 38 / 02 — A driver is named once

**To do** (verino; change note 0041)
- `devices:` in verino.yaml is enough: the drivers it names are fetched without a second list in `drivers:`; a version pin stays possible there. Briefs of today give the same bytes.
- `pio run -t pins` on every platform Verino has, not only on the ESP32 family.
- The pin solver takes a Nucleo's user button and LED when the brief asks for a button or a LED (`button` on B1 is refused today, so three examples have a pins.h by hand).

**Done when:** a brief without `drivers:` builds on an ESP32, an STM32, the nRF52840 and the M032; `-t pins` runs on one board of each; the pins.h of button on the Nucleo boards comes from the solver.
**Out of scope:** docs/design (the design session's).
