# Phase 14 — FreeRTOS on every board (history)

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [01-rtos-stm32](../steps/phase-14/01-rtos-stm32.md) | done | 6d2534f |
| [02-rtos-rest](../steps/phase-14/02-rtos-rest.md) | done | c74f4a4 |
| [02b-counters-c3](../steps/phase-14/02b-counters-c3.md) | done | 2333f30 |
| [03-gate](../steps/phase-14/03-gate.md) | done | 1659ca7 |

## Handoff notes

### phase-14/01-rtos-stm32 — done (6d2534f)
- What exists: Verino cd40aae (src/third_party/freertos, rtos_kernel.h, `uses_rtos()` in verino_pre.py), examples/rtos on 8 STM32 boards, spikes/rtos-load.
- Next step will use: `run_as_task()` and `BusLock` as in stm32cube.cpp; FreeRTOSConfig.h takes `VR_NVIC_PRIO_BITS` (3 on the nRF52840).
- Found: feature_matrix.py took a build that failed without a compiler error for a refusal; it is a failure now and shows the log.
- Run: `bash $PWD/scripts/scenarios.sh rtos-load rtos`

### phase-14/02-rtos-rest — done (c74f4a4)
- What exists: Verino 4333227 (rtos_app.cpp shared by three backends; nRF52840 tick from TIMER4), `two_tasks` example on all 23 boards, the assistant's line on tasks.
- Found by the kernel's own checks: GPIO and timer interrupts of the RT1064 ran at priority 0 (Verino, fixed); Renode gives the nRF52840 8 priority bits, it has 3.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md` with the logs of a full run.
- Run: `python3 checks/example_try.py --examples two_tasks --boards nrf52840_dk`

### phase-14/02b-counters-c3 and phase-13/05-gate — done (2333f30)
- What exists: Verino a572a36 (soft_counter.h: vr::Counter and vr::Encoder on the ESP32-C3 by interrupts, 4 and 2 at most); `pin_matrix.py --read`.
- Full run 51569371622 green: docs/pins.md and docs/parts.md are from it, with the Nucleo-H743ZI.
- Next step will use: docs/features.md needs the logs of a run with Verino a572a36 or later (tasks, counters).
- Run: `python3 checks/pin_matrix.py --read LOG --table docs/pins.md`
