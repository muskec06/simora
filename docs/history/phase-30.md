# Phase 30 — Code that never ran

## Handoff notes

### phase-30/03 — done (37e93e0)
- simora/livecoverage.py (`LiveCoverage`): message `coverage` once a device second; marks beside the editor's lines, "Never ran: …" under the build; assistant's and MCP's action
  `coverage` (functions and lines with their text); task `pump-never-tried`; page cases `cover_c3`, `cover_f411` with twins.
- The build base has -g for the app's files; a kept firmware keeps the app's objects; include/simora-exact (button "Make the lines exact") gives -O0, never by default: it is not the app that ships.
- Cost: none measurable alone on the machine (BlackPill 1.00 of real time with and without, engine 54 to 69 % CPU; C3 14 %; the gateway example equal too).
- Found: after hibernate and wake Renode's hooks were dead and code that ran was called "never ran"; mended, in scenario-blackpill of spikes/coverage.
- Run: `python3 checks/web_page.py --chrome <chrome> cover_c3 cover_f411`
- Open: the first build of each board after this change compiles the framework again (platformio.ini changed).

### phase-30/02 — done (719f5be)
- simora/dwarfline.py `rows(elf)` (DWARF 2 to 5, own reader, no dependency); report `coverage.lines: {file: {ran, never, unsure}}`, `lines_percent`, `lines_exact`; key
  `min_lines_percent`; `--lcov FILE` for `simora run` and `simora coverage`. Needs `build_src_flags = -g`: BlackPill's firmware.bin is the same with and without it.
- checks/coverage_lines.py against gcov, eight builds: with -O0 every line with code agrees (BlackPill, C3); release builds leave 12 to 21 of 38 lines `unsure`, 1 wrong (nRF52840, GCC 7).
- One hook a line, taken away when it fires: no measurable cost (BlackPill 5.8 s without, 5.8 s with it, three runs each).
- Next step will use: `Coverage(firmware, want).report(engine)` in a live session; marks in the editor want -g -O0 for the app's own files (simora/build.py), and the stack grows with -O0.
- Run: `python3 checks/coverage_lines.py blackpill blackpill_o0`

### phase-30/01 — done (7228cbf)
- simora/coverage.py `Coverage(firmware, want)`, report `coverage`: `functions`, `percent`, `ran`, `never`, `not_linked`; scenario key `coverage: {min_percent, ran, of}`;
  `simora run --coverage`, `simora coverage <report.json> ...` (several runs together). Off unless asked; esp-emulator refused.
- Engines take `functions=` (addresses) and answer `functions_run()`: a hook that fires once on Renode (Functions.cs), `-d in_asm -dfilter` on QEMU. Three runs each of power-time with and
  without: BlackPill 7.3 / 7.4 s, ESP32 4.7 / 4.8, C3 0.96 / 1.01, less than runs differ among themselves. 41 pairs of flash-wear, power-cut, power-time and coverage pass.
- spikes/coverage on seven boards with twins; checks/coverage_list.py compares with the marks in the source, function by function, and runs in the full run's `page` job.
- Next step will use: lines need the blocks (Renode's `SetHookAtBlockBegin`, 1.75 times slower) and debug information, which PlatformIO's STM32, nRF52 and i.MX RT builds do not have.
- Run: `python3 checks/coverage_list.py blackpill esp32c3`
