# Phase 10 / 02 — Every kind of part on every board

**Goal:** each part the workbench offers works on each board, or the workbench says why not.

**Seen:** the evaluation tasks' reference apps name their pins as pins::NAME, so the same app and checks run on any board. The first runs of
`checks/task_matrix.py` found that a PWM duty of 0 could leave an STM32 output high, that a pin write on the RT1064 changed the whole port,
that the fan tachometer was silent on Renode, and that 11 boards had no pins for RS-485 and the modem.

**To do**
- `checks/task_matrix.py`: 23 tasks (one for each kind of part and service) on every board, in the full Actions run.
- Fix what fails; what stays refused is in docs/limits.md with its reason, and the board list of the parts dialog says so before the build.
- docs/pins.md gets a second table with the result by task and board.

**Done when:** no task fails on any board, and every "not offered" has a sentence that a person understands.

**Out of scope:** clock speeds above what the parts take; two parts of a kind on one board.
