# Phase 30 — Code that never ran

## Handoff notes

### phase-30/01 — done (7228cbf)
- simora/coverage.py `Coverage(firmware, want)`, report `coverage`: `functions`, `percent`, `ran`, `never`, `not_linked`; scenario key `coverage: {min_percent, ran, of}`;
  `simora run --coverage`, `simora coverage <report.json> ...` (several runs together). Off unless asked; esp-emulator refused.
- Engines take `functions=` (addresses) and answer `functions_run()`: a hook that fires once on Renode (Functions.cs), `-d in_asm -dfilter` on QEMU. Three runs each of power-time with and
  without: BlackPill 7.3 / 7.4 s, ESP32 4.7 / 4.8, C3 0.96 / 1.01, less than runs differ among themselves. 41 pairs of flash-wear, power-cut, power-time and coverage pass.
- spikes/coverage on seven boards with twins; checks/coverage_list.py compares with the marks in the source, function by function, and runs in the full run's `page` job.
- Next step will use: lines need the blocks (Renode's `SetHookAtBlockBegin`, 1.75 times slower) and debug information, which PlatformIO's STM32, nRF52 and i.MX RT builds do not have.
- Run: `python3 checks/coverage_list.py blackpill esp32c3`
