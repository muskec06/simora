# Phase 4 / 03 — GPS bytes arrive late on the Nucleo-F411RE

**Goal:** Verino's `examples/buses` passes on `nucleo_f411re` like on the F446RE, with a twin.

**Known** (Verino `docs/plan/phase-c.md`, C-61 follow-ups): the firmware clock is right; GPS fix N reaches the firmware
at about 1.79 N virtual seconds, the ratio of host time to virtual time in that run. So the bytes of
`simora/services/gps.py` seem to reach USART1 by host time. Not the DMA, not SPI, not `timer_hz`.

**To do**
- Measure again first: `emulation SetAdvanceImmediately` and the WFI `delay_ms` came after those notes.
- Look at how `simora/services/serial.py` (`SerialLink`) and Renode's socket terminal hand bytes over between slices.
- If bytes can arrive by host time on one platform, they can on all: add a check that fails on that.

**Done when:** scenario and twin exist for the F411RE and pass/fail as they must; the lesson is in docs/lessons.md.

**Out of scope:** other boards' scenarios beyond a rerun of `buses`.
