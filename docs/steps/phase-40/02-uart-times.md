# Phase 40 / 02 — A line on the console has its own time

A pin's change has an exact time, a line of the console only the end of its slice: `at_s` is up to 100 ms late, and a window behind such a line begins as late (39/05).

**To do** (simora)
- Find out what each engine can tell of a byte's time: Renode a hook on the UART, QEMU a patch of the character device or the UART, esp-emulator the time in its messages.
- Lines carry that time in the report, uart.log stays as it is; a window begins at the line that the step before found.
- Measure what it costs a firmware that prints a lot.

**Done when:** a pair whose deadline runs from line to line and is missed by 20 ms fails on the three engines, and a full run is green.
