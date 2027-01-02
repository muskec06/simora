# Phase 50 — Old answers, the i.MX RT's DMA: steps and handoff notes

### phase-50/01 and 02 — done (7f6d2ef and the commit of this line)
- What exists: models/dht.py `early` (the age of an answer that is not the value of now; in a failed step's hint and the report's `early_reads`), `told` with `timing: warn` over 10 s; spikes/dht-old on the ESP32-C3, C5 and the BlackPill.
- "room answered with what it measured 12.0 s before, not with the value of now: ... the second of two reads, 2 s apart, brings the value".
- Done ahead of 49/04, whose full run (53291312159, sha 5cda4e5) does not have it: a run of `gpio-dht dht-old idf-pins libraries` before main.
- 50/02: spikes/nuvoton refused.c (`refused`, `refused-blind`): the USCI ends a write with NACKIF where the part refuses a byte; Numicro.cs was right as it stood.
- Next step will use: 50/03, ImxrtLpuart.cs and the DMAMUX of the i.MX RT.
- Run: `python -m simora run spikes/dht-old/sim/scenario-esp32c3-fail.yaml`
