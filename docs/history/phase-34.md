# Phase 34 — Nuvoton M031 in depth

### phase-34/01 — done (d2c8ffd)
- What exists: chipdata/numicro/parts.json (38 parts, units and pins), simora/numicro.py (`part`, `parts`, `lacks`, `--import-parts`), Numicro.cs `SimoraNumicroMissing(part)`:
  what is written is lost, the failure says "bpwm0: the M032SE3AE has no such unit"; check.py `_numicro` asks for pins and buses.
- PlatformIO boards generic_m031sd2ae, -fc1ae, -eb0ae, -fb0ae: the four that a Turkish distributor has most of (by a search engine's copies of its pages, undated).
- Run: `bash scripts/scenarios.sh nuvoton`. Our own QSPI and BPWM scenarios had been green on a chip without these units.
