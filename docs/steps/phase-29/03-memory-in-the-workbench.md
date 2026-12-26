# Phase 29 / 03 — Stack and heap in the workbench

**Goal:** the person sees before the first board that a stack is nearly full.

**To do**
- A note in the event list when a stack has less left than a safe rest, and once when it runs over; the build line keeps its static RAM, the running session adds the stacks.
- The assistant can read it; "Try failures" (docs/stress.md) looks at it too, because error paths go deepest.
- One evaluation task with its twin: an app that restarts now and then because a task's stack is too small (selftest only; T-020).

**Done when:** the page case and its twin pass on one ESP32 and one STM32 board; the selftest passes.

**Out of scope:** a graph of the memory.
