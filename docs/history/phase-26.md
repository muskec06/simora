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

### phase-26/03 — done (f20d701)
- simora/liveupdate.py `LiveSession.offer_update(image, path, interrupt)`; `Bench.offer_update(files, parts, path, interrupt)` builds while the session runs; messages
  `offer_update` and `update`, assistant tool `offer_update`, page: Update in the Network panel; example ota_update; build environments `<board>_ota` (buildbase).
- ESP32, S3, C3: power cut, server stops, damaged byte, a version that never confirms: each from the page, twin included. The bootloader and the flash say what runs.
- QEMU patch 0024: the interrupt matrix of the ESP32 and S3; before it a software restart could crash an ESP32 app for good.
- Run: `python3 checks/web_page.py update_c3 update_s3`; `python3 checks/example_try.py --examples ota_update`
- Open: full run 51858587770: 842 of 843 pairs, the rest green; the one, gpio-sonar on the S3, also fails without the patch and has `icount: 3` now; ESP32 apps with a network run at a third of real time.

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

### phase-26/04 — done (769a18d)
- Nine tasks in simora/evals; checks `follow`, `power`, `flash`, `offer`, `update` (simora/evals.py `Check.step`). Round 27: 5 of 6, after the fixes 3 of 3 on fresh tasks.
- Fixed: the prompt (vr::AnalogStream, vr::Settings, vr::Every in tasks), `driver_api` gives Verino's headers, tool answers have `outputs` and `chip_setup`.
- Verino 7b7d7e0: the simulator's Ethernet took GPIO5 (SCL of the ESP32-C3). Scenario spikes/i2c-env/sim/scenario-esp32c3-net.yaml.
- Run: `python3 -m simora eval --selftest --tasks two-cores,update-goes-back`

### phase-26/05 — done (2d6dfde)
- Full run 51919901682 on 6d2f581: every job green, 844 of 844 pairs. docs/features.md, parts.md and pins.md from the run: unchanged.
- Report: docs/reports/2026-12-26-phase-26-phase-end.md. Phase 26: docs/history/phase-26.md. Phase 27: docs/steps/phase-27 (T-044).
- Next step will use: checks/feature_matrix.py `FEATURES`, `attempt(...)`.
