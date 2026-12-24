# Phase 14 — FreeRTOS on every board (history)

### phase-14/01-rtos-stm32 — done (6d2534f)
- What exists: Verino cd40aae (src/third_party/freertos, rtos_kernel.h, `uses_rtos()` in verino_pre.py), examples/rtos on 8 STM32 boards, spikes/rtos-load.
- Next step will use: `run_as_task()` and `BusLock` as in stm32cube.cpp; FreeRTOSConfig.h takes `VR_NVIC_PRIO_BITS` (3 on the nRF52840).
- Found: feature_matrix.py took a build that failed without a compiler error for a refusal; it is a failure now and shows the log.
- Run: `bash $PWD/scripts/scenarios.sh rtos-load rtos`
