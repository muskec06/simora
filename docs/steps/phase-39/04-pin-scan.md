# Phase 39 / 04 — The pin scan on Actions, and for a chip that restarts

checks/pin_scan.py runs by hand only. In an own project whose chip restarts all the time the scan can miss the I2C unit.

**To do** (simora)
- The check as a part of the first-use jobs on Actions.
- Find what a restart wipes (the scan reads the engine's registers at the end) and keep what was seen before it.

**Done when:** the job is green, and a sketch that restarts because its sensor is missing gets its bus proposed on QEMU and Renode.
