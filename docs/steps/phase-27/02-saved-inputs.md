# Phase 27 / 02 — A saved project keeps its inputs

**Goal:** a person opens yesterday's project and finds the sensor values and signals as they were.

**Known:** a saved project keeps files, parts and board (simora/projectzip.py); inputs, signals and faults are lost (docs/limits.md).

**To do**
- The project file holds the inputs that were set, the signals (tone, noise, recording) and nothing else; an older file opens as before.
- The downloaded project's scenario starts with the same inputs and signals, so that a command-line run gives what the page showed.
- The page shows the chip setup note ("i2c0: no pin carries SCL") that the assistant already gets.

**Done when:** save, close, open: the same reading, on one QEMU and one Renode board, from the browser; the zip's scenario passes, its twin fails.

**Out of scope:** the state of the flash or the running program.
