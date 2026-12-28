# Phase 33 — Nuvoton NuMicro, PlatformIO

## Handoff notes

### phase-33/01a — done (b19d736), while phase 31's last full run went on
- `platform: "numicro:M032SE3AE"`: Numicro.cs (`SimoraNumicroSys` holds clocks, locks, pin functions; every unit asks it with `Clocked`, `HasPin`), numicro.py (`part`, `signals`, `generate`).
- Seven of Nuvoton's samples run as they come (UART, GPIO twice, TIMER twice, WDT, PLL), and setup.c with three ways to forget something: ten pairs. Reset values from the manual, Rev 2.02.
- Next step will use: `sysbus.sys Report`, `numicro.signals()`, check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: power-down only idles; units without a model keep what is written (docs/limits.md).

### phase-33/01b — done (6909784)
- `simora init app.elf --board NuMaker-M032SE` (or a part number): console, first line, pins (pinscan.py `numicro`), scenario and twin. numicro.py `chip_of`, `BOARDS`.
- Report `clock`: core_hz, pclk0_hz, pclk1_hz. A write to a locked register is a "chip setup" hint (Numicro.cs `Lacks(…, "unlock …")`).
- Next step will use: `init.find` (a PlatformIO project's `board_build.mcu` reaches `board_of`), spikes/nuvoton/build.sh. Run: `python3 checks/init_projects.py --spikes nuvoton`
- Found: Renode could not open an ELF file with a space in its name (folders were mended in 31/04c). Open: the page has no NuMaker board (33/04).

## Steps

While the phase is active: docs/STATUS.md
