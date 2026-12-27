# Phase 31 / 04 — A customer's project in the workbench

**Goal:** `simora app --project <folder>` opens a PlatformIO project or an ELF file; parts are wired on the page and the firmware runs live.

**To do**
- The session starts from a built firmware; a project folder is built with its own platformio.ini, not with the workbench's build base. Its files are never changed.
- The page: which pins the firmware set up (known from the engine) offered first when a part is added; no editor for an ELF file alone.
- Everything that reads the running firmware (stress, coverage, memory, battery) works on it or says why not.
- Page cases with twins; server mode refuses the option (it runs the user's own build scripts on this computer).

**Done when:** a stranger's Arduino project with a sensor runs in the page without a change to its files.

**Out of scope:** uploading projects to a server (phase 7).
