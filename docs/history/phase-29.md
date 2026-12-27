# Phase 29 — Stack and heap from outside

| Step | State | Commit |
| --- | --- | --- |
| [01-stack-depth](../steps/phase-29/01-stack-depth.md) | done | 29b89ba |
| [02-memory-over-time](../steps/phase-29/02-memory-over-time.md) | done | 1632555 |
| [03-memory-in-the-workbench](../steps/phase-29/03-memory-in-the-workbench.md) | done | 0990593 |
| [04-sleep-at-full-speed](../steps/phase-29/04-sleep-at-full-speed.md) | done | 0b98f16 |
| [05-gate](../steps/phase-29/05-gate.md) | done | 742cb0f |

Gate: full run 52085078218 on 548e1d0, all green: 876 of 876 pairs, 539 part tasks, 337 features (23 refused), 1804 pin checks, 20 stress runs.

## Handoff notes

### phase-29/05 — done (742cb0f)
- Full run 52085078218 on 548e1d0, every job green: 876 of 876 pairs, 539 part tasks, 337 features, 1804 pin checks, 20 stress runs. The generated documents did not change.
- First time on Actions: sleep_pace, stack_depth, heap_loss, the page cases memory_c3 and memory_f411; all pass. The job's log hid the lines of stack_depth and heap_loss; ci.yml shows them now.
- vibration/esp32s3 passed; the single failure of the run before stays unexplained.
- Next step will use: QEMU `-d in_asm -D <file>` (`SIMORA_QEMU_ARGS` tries it by hand) and Renode's `TranslationCPU.SetHookAtBlockBegin`, a peripheral loaded as PowerTime.cs is; numbers in the step file.
- Decision: T-047, phase 30.

### phase-29/04 — done (0b98f16)
- QEMU patch 0029: while the RTC models sleep, `simora_cpus_sleep()` (system/cpus.c) keeps every CPU still and -icount moves on to the wake-up. Device seconds a second in
  battery_logger: ESP32-C3 0.31 → 12.2, ESP32 0.57 → 14.5 (waiting with vr::delay_ms: 7.7 and 5.3), S3 8.5. `power_time` agrees with the old engine within 1.3 ms in 8 s.
- 49 scenario pairs pass unchanged. checks/sleep_pace.py (light, deep, waiting, a twin that computes) runs in the full run's `page` job.
- Run: `python3 checks/sleep_pace.py --boards esp32c3`
- Next step will use: the full Actions run; it builds the engines anew and has three checks that never ran there (sleep_pace, stack_depth, heap_loss).
- Open: the start after a deep sleep: 0.35 s of the ESP32 take about 1.8 s of computer time.

### phase-29/03 — done (0990593)
- simora/livememory.py: message `memory` (stacks, heap) about once a device second, at most 5 % of the time; notes, each once: a stack with less than 256 bytes left, one that ran over,
  a heap that keeps growing (seen over 30 s and again over twice as long). Page: a line under the build's own (`memoryLine`, bench.js).
- `stacks.narrow(stacks)` has the words; assistant and MCP action `memory`; `simora stress` finds `stack` (warning) and `overflow` (fail) after each trial; evaluation check `stacks: {min_left}`.
- Page cases memory_c3 and memory_f411 with twins, task restarts-when-warm (selftest 2/2). No false note in the examples on the ESP32-C3.
- `main` of i.MX RT and nRF52840 ends at the static data or heap now, no longer at the linker's reserve
  (`__StackLimit`, 1 KB on the RT1064): three W5500 examples would have got a false note.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium memory_c3 memory_f411`
- Next step will use: patch files in simora/engines/qemu-patches (the RTC models), checks/net_pace.py as the pattern.

### phase-29/02 — done (1632555)
- simora/heap.py `Heap(firmware, want, since).sample(engine, vt, t0)` after each slice → report `heap`: `in_use`, `most`, `lost_per_hour`, `over_s`; scenario key
  `heap: {max_lost_per_hour: 0, from: 2s}`. ESP-IDF's heap and newlib-nano's malloc(); lost when the low point rises in each fifth of the run.
- Against the formula (checks/heap_loss.py, six boards): 1.2 to 3.1 % off; an HTTP server with 30 requests loses nothing, its twin 304 bytes a request.
- `main` in the stacks begins above the heap now; twin nucleo_g071rb_deep: the stack writes into the heap, the app goes on, only the stack check tells.
- Next step will use: `Heap.report()` and `stacks.look()` in a live session (`run.heap` samples once a second there already).
- Run: `bash scripts/scenarios.sh heap`
- Open: both checks run in the full run's `page` job from now on; not tried there yet.

### phase-29/01 — done (29b89ba)
- simora/stacks.py `look(firmware, engine)` → report `stacks`: each FreeRTOS task, `main` without an RTOS and the interrupts, least left first; scenario key
  `stacks: {min_left: 1024, of: [names]}`. Read from outside, the firmware unchanged. esp-emulator does not offer it: refused by the check.
- Engines: `memory(at, n)`, `lowest_used(low, high)` in qemu.py and renode.py; symbols with `elfsym.objects(path, names)`.
- spikes/stacks on seven boards with twins; checks/stack_depth.py: equal to the compiler's `-fstack-usage` on Cortex-M, 8 and 12 bytes more on ESP32 and C3.
- Next step will use: `Ram(engine)` and `objects()` for the heap; checks/stack_depth.py belongs in the full run of the gate.
- Run: `bash scripts/scenarios.sh stacks`
