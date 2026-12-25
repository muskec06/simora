# Phase 24 — Updates and flash life

| Step | State | Commit |
| --- | --- | --- |
| [01-flash-wear](../steps/phase-24/01-flash-wear.md) | done | d540c6f |
| [02-interrupted-update](../steps/phase-24/02-interrupted-update.md) | done | e0060df |
| [03-update-in-stress](../steps/phase-24/03-update-in-stress.md) | done | cc50adb |
| [04-gate](../steps/phase-24/04-gate.md) | done | 7f0bf50 |

Gate: full run 51786814067 on 3f3d748: 815 of 824 pairs, everything else green. The 9 pairs of spikes/update had no firmware (ignored sdkconfig.sim*);
after the fix they passed, 7 on Actions (51797621968), all 9 in the session.

## Handoff notes

### phase-24/01 — done (d540c6f)
- simora/flashwear.py (`FlashWear.poll/summary/note`): sector erases from renode.log and qemu.log; life = data sheet cycles x time between erases. Report `flash_wear`,
  scenario key `flash_years` (fails the run), hint, workbench note, JUnit case. Simora's flash units log each erase; FlashTell.cs for Renode's F4 and H7 units.
- spikes/flash-wear on 12 boards: expected life from the layout of Verino's store and of NVS; the twin asks for more.
- Found: `vr::Settings` (STM32, nRF52, RT1064) erased every area twice in a round. Fixed in Verino: twice the life, half the pause.
- Next step will use: `power` steps and services http with Verino's examples/ota. Run: `bash scripts/scenarios.sh flash-wear`

### phase-24/02 — done (e0060df)
- spikes/update: version 1 fetches a new image that is `_v2` (works), `_hangs` (stops before its check) or `_early` (marks itself valid before it). ESP32-C3: power off in
  the download and in the first start, server stops, damaged byte, hang; ESP32 and S3: power off in the download; C6 (esp-emulator, over its Wi-Fi): that and the hang.
- HTTP routes of a scenario fail: `cut_at`, `flip`, `times` (simora/services/http.py).
- The hint speaks of flash wear unasked from six erases of a sector on (an update erases its state sector three times).
- Next step will use: `FlashWear` in simora/stress.py, power cuts at the time of an erase. Run: `bash scripts/scenarios.sh update`

### phase-24/03 — done (cc50adb)
- `simora stress`: finding `wear` (a sector would not last a year at the pace of the normal work) and power cuts at the end of an erase (`Run.cut_at_erase`, FlashKeep.cs `At`):
  a kept number that is back at its first value is `lost`. Three apps in spikes/flash-save, `python3 checks/stress_kinds.py --flash`.
- QEMU patch 0021: a slice could end 5 s late when the guest went idle at that moment (found with 2 ms slices). After a power cut FlashWear reads the new log from its start.
- Next step will use: the full run on this commit (new engine build). Run: `bash scripts/scenarios.sh flash-save`
