# Phase 49 — Pads, refused bytes, early reads: steps and handoff notes

| Step | State | Commit |
| --- | --- | --- |
| [49/01-imxrt-inputs](../steps/phase-49/01-imxrt-inputs.md) | done | fd827db |
| [49/02-refused-byte](../steps/phase-49/02-refused-byte.md) | done | 4c90d07 |
| [49/03-read-too-early](../steps/phase-49/03-read-too-early.md) | done | aacc81d |
| [49/04-gate](../steps/phase-49/04-gate.md) | done | the commit of this line |

### phase-49/01 to 03 — done (fd827db, 4c90d07, aacc81d)
- What exists: pulls of the i.MX RT's pads (Pulls.cs, ImxrtGpio.cs `Directed`; spikes/pulls on the RT and the Zero); a byte refused in the middle of a write in ImxrtLpi2c.cs, NrfSerial.cs, Numicro.cs (spikes/refused-byte, 5 boards);
  "the DS18B20 was read 402 ms after the start of a conversion that takes 750 ms" on QEMU (patch 0050), Renode and esp-emulator, in strict and `timing: warn` runs (spikes/ds18b20-early).
- Mended: a DS18B20's reset during its conversion was not seen on Renode (-0.06 C instead of 85).
- QEMU has a new archive (d8fd0e19da6d).
- Run: `python -m simora run spikes/ds18b20-early/sim/scenario-esp32c3-fail.yaml`
- Next step will use: 49/04, the gate.

### phase-49/04 — done (9d850c8 and the commit of this line)
- What exists: version 0.16.0, report docs/reports/2027-01-02-phase-49-phase-end.md; parts.md, features.md and pins.md came out as they were.
- Full run 53291312159 (5cda4e5): 1457 scenario pairs, 33 of 34 jobs green; the page job's hints failed there and again in 53304557081 (`blink_knob`, `servo_knob`): a real fault.
- Found: a closed page holds its place (4 on the server) until its engine has stopped; a page opened meanwhile was refused and stayed empty. `Limits.place()` (serve.py) waits for it. 8 pages, 4 at a time: 4 refused before, 0 now.
- The page job with the mend: green (53312604123). Main takes it with phase 50's full run, as 50/03 is in between.
- Next step will use: the full run of phase 50 (53307955061, c4ebc54).
