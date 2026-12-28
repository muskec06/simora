# Phase 33 / 01b — Start from a firmware file

**To do**
- `simora init app.elf --board M032SE` (and NuMaker names): the platform, the console's UART from the firmware's pin functions, a scenario with its twin (init.py `known`, `nearest`, `consoles`).
- pinscan.py: an `m031` scan (GPx_MFP, GPIO modes); report key `clock` from `sysbus.sys Report`; the hints of `setup_faults` for this chip.
- docs/init.md.

**Done when:** one of Nuvoton's samples, given as an ELF file only, gets a green scenario and a red twin without an edit.
