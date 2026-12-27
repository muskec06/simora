# Phase 29 — Stack and heap from outside

## Handoff notes

### phase-29/01 — done (29b89ba)
- simora/stacks.py `look(firmware, engine)` → report `stacks`: each FreeRTOS task, `main` without an RTOS and the interrupts, least left first; scenario key
  `stacks: {min_left: 1024, of: [names]}`. Read from outside, the firmware unchanged. esp-emulator does not offer it: refused by the check.
- Engines: `memory(at, n)`, `lowest_used(low, high)` in qemu.py and renode.py; symbols with `elfsym.objects(path, names)`.
- spikes/stacks on seven boards with twins; checks/stack_depth.py: equal to the compiler's `-fstack-usage` on Cortex-M, 8 and 12 bytes more on ESP32 and C3.
- Next step will use: `Ram(engine)` and `objects()` for the heap; checks/stack_depth.py belongs in the full run of the gate.
- Run: `bash scripts/scenarios.sh stacks`
