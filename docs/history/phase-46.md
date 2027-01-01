# Phase 46 — older handoff notes

### phase-46/01 — done (8ab0851)
- What exists: `board.timing: strict|warn`; `RegisterDevice.too_early(until, what, real)` and `told` (simora/model.py), asked in 17 models; report `too_early`; live message `timing`; the switch in the head of Events.
- Next step will use: a new model asks `too_early()` only where a right driver never comes; busy bits and an EEPROM's silence stay true.
- Run: `python3 checks/web_page.py early_f411 early_c3`
- Decision: T-061. Open: a DS18B20 read too early is not told (the engine plays it).

### phase-42 to 45 gates — done (722a7e9)
- What exists: version 0.13.0, one report for the four phases; full Actions run 53134565374 on acf8580 (1281 pairs right; the page job mended, judged again by run 53146784277).
- Found: a restart of an STM32F4 read as a power-on since 45/05; the timing switch of the page too narrow. After a change of ClockTree.cs run verino's watchdog, spikes/coverage and own-stm32; after one of the page `checks/web_page.py usability first`.
- Next step will use: the list of short waits in spikes/ (46/02).
