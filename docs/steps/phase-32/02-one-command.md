# Phase 32 / 02 — One command

**Goal:** `pip install <wheel>`, then `simora setup`, then `simora init` in a project folder. No checkout, no `. scripts/env.sh`.

**To do**
- A wheel with what a run needs (models, schemas, chip data, the C# files, the page); the paths that assume a checkout are found and mended.
- `simora setup`: Renode from its own releases, QEMU from 01's archive (an address or a folder), each checked by its hash; esp-emulator only when the user says yes, from Espressif's release page.
  Engines are found in the cache folder without variables; a variable that is set still wins.
- `simora doctor`: what is there, what is missing and the one command that mends it. A run without its engine says the same.
- `scripts/setup.sh` uses the same code, so sessions and Actions test it every time.

**Done when:** in a clean container the three commands bring the project of 31/05's first trial to a green run and a red twin; the time and the download size are measured.

**Out of scope:** PyPI or any public place (owner).
