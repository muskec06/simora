# Phase 26 — Signals, updates and flash life for the workbench

| Step | State | Commit |
| --- | --- | --- |
| [01-signals-in-the-workbench](../steps/phase-26/01-signals-in-the-workbench.md) | done | 9e44e1a |
| [02-flash-life-from-bytes](../steps/phase-26/02-flash-life-from-bytes.md) | done | 3f463b8 |
| [03-updates-in-the-workbench](../steps/phase-26/03-updates-in-the-workbench.md) | done | f20d701 |
| [04-held-out-tasks](../steps/phase-26/04-held-out-tasks.md) | done | 769a18d |
| [05-gate](../steps/phase-26/05-gate.md) | done | 2d6dfde |

Gate: full run 51919901682 on 6d2f581, everything green: 844 of 844 pairs, 539 part tasks, 289 features (23 refused), 1804 pin checks, 16 stress runs.

## Handoff notes

### phase-26/02 — done (3f463b8)
- simora/flashfill.py `FlashFill.sample(vt, {address: bytes})`, `.life(now)`; `engine.flash_bytes(out)` on QEMU and Renode. Pictures only in runs with `flash_years`.
- Report `flash_fill` (store, size, bytes_per_day, life_years); scenario key `flash_store` (bytes) outside the ESP32 family. The erases decide when a run saw three.
- ESP32-C5 and C6 too: esp-emulator leaves its flash when it ends, first and last picture.
- Both ways on one run: 0.987 to 1.00 on nine boards (docs/lessons.md). Run: `bash scripts/scenarios.sh flash-wear`
- Next step will use: `cut_at`, `flip`, `times` of simora/services/http.py; spikes/update.

### phase-26/01 — done (9e44e1a)
- simora/livefeed.py `LiveSession.feed(part, signal, input, pin)`; message `signal` (docs/live-protocol.md), assistant and MCP tool `follow_signal`; page: the "∿" button
  beside a slider (web/page/js/follow.js): tone, noise, a CSV recording. The check of a scenario refuses the same things. Meter and capture show the signal.
- A client's recording comes as text; a file name is refused, it would read the server's files.
- ESP32-C3 and F411: 400 to 2000 mV read for 1.2 V ± 0.8 V; goes on after a power cut and after the engine was on disk.
- Run: `python3 checks/web_page.py signal_c3 signal_f411`
- Open: a saved project keeps no inputs, so no signal either.
