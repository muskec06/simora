# Phase 36 / 01 — Verino's first app on the NuMaker-M032SE

**Goal:** an app with a lamp, a button and a log line builds with Verino and runs in Simora.

**To do**
- Verino: change note for a new family; Nuvoton's device files in chipdata/nuvoton/ (Apache-2.0, by commit, NOTICE), as 0010 and 0022 did for NXP and Nordic.
- The PlatformIO platform `numicro` moves to Verino under Apache-2.0 (T-055: header, licence field); Simora uses it from there, or keeps its copy if a project without Verino needs it.
- src/backends/numicro.cpp: clock, delay, micros, log, `Pin` with interrupts, `Uart`; families.json, verino_pre.py; the M0 has no atomic and no hardware divide in the core.
- chipdata/boards/numaker_m032se.yaml with its source.

**Done when:** timer, button and UART examples pass with their twins; sizes are written down; CI of verino builds the family.
