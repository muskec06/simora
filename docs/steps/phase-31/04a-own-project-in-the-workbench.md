# Phase 31 / 04a — A customer's project in the workbench

Split from 04; 04b has the buses.

**Goal:** `simora app --project <folder>` opens a PlatformIO project, an ESP-IDF or CubeMX build or an ELF file; parts are put on pins on the page and the firmware runs live.

**To do**
- The session starts from a built firmware; a project folder is built with its own platformio.ini, not with the workbench's build base. Its files are never changed.
- Every pin of the chip can be chosen, and the user's choice is not argued with: the firmware's pins are fixed. No editor, no examples, no assistant.
- Everything that reads the running firmware (stress, coverage, memory, battery) works on it or says why not.
- Page cases with twins; server mode has no such option (it runs the user's own build scripts on this computer), and another web site's page gets nothing from the local server.

**Done when:** a stranger's button-and-LED project of each engine runs in the page, with a twin, without a change to its files.
