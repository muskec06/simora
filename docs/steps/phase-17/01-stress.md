# Phase 17 / 01 — `simora stress`: an app against everything that can fail

**Goal:** one command says how a firmware takes failing parts and power cuts, without a hand-written scenario for each.

**To do**
- `python3 -m simora stress <scenario.yaml>`: the scenario's steps bring the app to its normal work; then, in the same run, every I2C and SPI
  part is unplugged and plugged in, disturbed, and the power goes at several moments.
- Judged from what the app did before: a crash or restart, a hang, silence (prints on as if nothing had happened), no recovery.
- stress.json for agents, a table for people; exit code 1 on a crash, a hang or no recovery.

**Done when:** a good app passes and one bad app per kind of finding is caught, on QEMU, esp-emulator and Renode.

**Out of scope:** the workbench (02), pin parts.
