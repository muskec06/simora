# Phase 31 / 03 — From a project folder to the first run

**Goal:** `simora init` in a customer's PlatformIO project, or next to an ELF file, gives a scenario that runs.

**To do**
- Reads platformio.ini (board, framework, environments) or the ELF file (`--board`), writes `sim/scenario.yaml` with the board, the firmware's path and one step that holds:
  the first line the firmware really prints, taken from a short run. A twin that must fail beside it.
- Never overwrites a file; a board Simora does not have is said with the nearest one that it has.
- ESP-IDF's and CubeMX's own project folders (build/*.elf, the .ioc): the same from the ELF file.

**Done when:** on the projects of spikes/own, copied to an empty folder, `simora init` and `simora run` need no edit.

**Out of scope:** guessing the parts on the board from the source.
