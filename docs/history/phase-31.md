# Phase 31 — Bring your own project

## Handoff notes

### phase-31/01a — done (c57e22d)
- QEMU patch 0030: QIO, QOUT and DOUT flash, the S3's and C3's PLL_FREQ_SEL; docs/upstream/espressif-qemu-qio-flash.md. spikes/own: ESP-IDF and Arduino without
  Verino on the ESP32, S3 and C3. Run: `bash scripts/scenarios.sh own`

### phase-31/01b — done (c57e22d)
- engines/ClockTree.cs: an STM32 runs at the clock its firmware writes to RCC when the scenario has no `systick_hz` and `timer_hz`; crystal `board.hse_hz`; report key `clock`
  with a `note` where the scenario says otherwise. spikes/own-stm32 (gen.py writes it): STM32Cube on eight families, with and without a clock set-up, Arduino on six.
- Found: a second write hook on a Renode unit replaces the first (reset flags could not be cleared on strict boards); F1 timers had no default pins without AFIO.
- The full run 52151955810 has all STM32 scenarios green; its notes found seven scenarios with a wrong clock (F446, F767), corrected. Next step will use: `Renode.stm32_clock()`.
- Run: `bash scripts/scenarios.sh own-stm32`
