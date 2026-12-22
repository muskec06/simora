# Phase 5 / 02 — Kit for the first run on real boards

**Goal:** with a board on the desk, one command and one page of instructions produce a parity result.

**To do**
- Per board (ESP32, ESP32-C3, BlackPill F411): firmware, `hwcheck.yaml` list, wiring and parts list in one folder.
- One report format that holds the board's lines beside Simora's for the same firmware; differences listed.
- Tolerances from the datasheets, never from a measurement.
- Try it with Simora in the place of the board: equal passes, a broken twin is reported as a difference.

**Done when:** the dry run passes and its twin fails; the report says "dry run", never "hardware".

**Out of scope:** claims about hardware; the modem.
