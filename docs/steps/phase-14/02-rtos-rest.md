# Phase 14 / 02 — FreeRTOS on the other boards

**Goal:** the "rtos" column of docs/features.md says yes, or a reason that is more than "not done".

**To do**
- The remaining STM32 families, then the nRF52840 and the i.MX RT1064, if a kernel of a fitting licence is at hand there.
- What the workbench's assistant and hints say about tasks; example with tasks on the workbench if none exists.

**Done when:** `checks/feature_matrix.py --features rtos` passes on every board that lists it.

**Out of scope:** other kernels (Zephyr, ThreadX).
