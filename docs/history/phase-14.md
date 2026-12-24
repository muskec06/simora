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
