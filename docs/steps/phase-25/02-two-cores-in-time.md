# Phase 25 / 02 — Two cores that keep their time

**Goal:** a task that samples on one core loses nothing while the other core computes, as long as the chip would manage it.

**Known (2026-12-25, trial with a private firmware on the ESP32-S3):** a queue that holds 19 ms, read every 10 ms at the latest, overflowed again and again, with `icount` 0 and 2,
in Simora's runner and with the patched QEMU alone. Not compared with the unpatched QEMU: the cause is open.

**To do**
- A spike of our own: a sampling task on core 1 (timer, queue with a time limit), a computing task on core 0; it prints the longest gap. ESP32 and ESP32-S3.
- Compare the unpatched and the patched QEMU, with and without Simora's slices. Suspects: the switch between the cores (every 100 us, patch 0001), idle jumps of
  `-icount sleep=off`, a flash write that stops both cores.
- Fix it, or write the limit into docs/limits.md with the measured number.

**Done when:** the longest gap has an expected value from the spike's own times and the spike meets it, the twin (a load that no chip manages) fails; or the limit is documented.

**Out of scope:** speed of single instructions, caches.
