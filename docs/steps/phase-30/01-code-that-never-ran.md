# Phase 30 / 01 — Code that never ran

**Goal:** a run lists the functions of the unchanged firmware that never ran, read from outside.

Tried at the gate of phase 29 on spikes/power-time, results of the scenarios unchanged:
- QEMU: `-d in_asm -D <file>` logs each block once, when it is first translated: 4.45 → 5.0 s on the ESP32, no difference on the C3. The file has 5 to 11 MB with ESP-IDF;
  `-dfilter` can keep it to the firmware's addresses. A block that is translated is about to run; whether an interrupt can come between is to be checked.
- Renode: `TranslationCPU.SetHookAtBlockBegin` with a set of addresses, 33 million calls in 8 s: 7.2 → 12.5 s on the BlackPill. So only on request.

**To do**
- One interface for the engines: the addresses of blocks that ran, over resets and deep sleep. esp-emulator: refused by the check, no guess.
- Functions from the ELF file (simora/elfsym.py); whose they are: the app, Verino or the framework, from the map of source files or the names, decided by a look at both.
- Scenario key `coverage: {...}` and report `coverage`: share of the app's functions that ran and the names of those that did not. Several scenarios of one firmware add up.
- Checks: a spike whose functions run or not by design, on one board an engine and chip family; twin with a floor that the run cannot reach.

**Done when:** on the spike the list equals what the source says, function by function; the run time without the key does not change.

**Out of scope:** lines and branches (02), the workbench (03).
