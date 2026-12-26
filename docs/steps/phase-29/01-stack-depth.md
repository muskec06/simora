# Phase 29 / 01 — How deep the stack went

**Goal:** a run says how much of each stack the firmware has used, and how much was left, without a change to the firmware.

**To do**
- Look first at what is there: Renode fills RAM (RamFill.cs), FreeRTOS fills task stacks with 0xA5, ESP-IDF does too; simora/elfsym.py finds symbols. The main stack of
  an STM32 app has no task: its limit is the end of the static data, its depth the lowest address the CPU pushed to.
- Report `stacks`: for the main stack, the interrupt stack where there is one, and each FreeRTOS task: size, deepest use, bytes left. An engine or firmware that
  does not let it be read says so, no guess (esp-emulator, a stripped file).
- Expected values: a recursion of known depth and frame size, taken from the compiler's own `-fstack-usage` output, not typed by hand.
- Twin: a task whose stack is too small for the same call.

**Done when:** the reported depth matches the compiler's numbers on one board an engine and chip family; the twin fails and names the task.

**Out of scope:** the heap (02), the workbench (03).
