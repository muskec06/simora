# Phase 6 / 03c — ESP32-C6: workbench, assistant, examples

**Needs:** 03a (03b for pin sensors).

**Goal:** the C6 is a board like the C3 for the user.

**To do**
- Workbench board with template (simora/appboards.py; the build base has the env already), live session, `BUS_PIN_BOARDS`
  from Verino's board file, a clear message when esp-emu is not installed.
- Two assistant tasks; the driver matrix of 01 on the C6 (checks/driver_evidence.py).
- The C6 env in Verino's examples (pushing to verino needs the owner's word).

**Done when:** a template builds and runs live on the C6 in the workbench; the matrix has a C6 column.

**Out of scope:** Thread, Zigbee, Wi-Fi 6 features.
