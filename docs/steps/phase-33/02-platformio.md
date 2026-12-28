# Phase 33 / 02 — `pio run -t simulate`

**To do**
- One extra script for PlatformIO: a target `simulate` that runs `sim/scenario*.yaml` with their twins after `buildprog`, for every board Simora knows; `simora init` offers the line.
- A NuMicro platform used from a folder, so that `pio run` builds M031 firmware from Nuvoton's package (StdDriver as sources, not as a library).
- An exit code 2 is an error, not a twin that failed.

**Out of scope:** publishing the platform (the owner decides), upload to a board.

**Done when:** one own project per chip family runs from PlatformIO with its twin; a broken build says so.
