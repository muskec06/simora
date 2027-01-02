# Phase 51 / 01 — NXP's own SDK on the i.MX RT, without Verino and Zephyr

**Goal:** firmware that uses NXP's drivers alone runs as it is; docs/limits.md names it as not tried.

**To do**
- A small project with NXP's fsl drivers (in PlatformIO's framework-zephyr, BSD-3-Clause; referenced, not copied): the clock set-up through the PLLs, GPIO interrupt, LPUART with interrupt, LPI2C with a part, PIT.
- Look at the stand-ins that Renode leaves with another value at every read (dcdc, wdog2, wdog3): replace those that a driver reads.
- Pairs with twins.

**Done when:** the pairs pass and docs/limits.md names the SDK among the tried ones.

**Out of scope:** USB, Ethernet, LCD, SD card.
