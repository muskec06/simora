# espressif/qemu: SYSTIMER period mode restarts its period when the counter is loaded (ESP32-S3: both FreeRTOS ticks at once)

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-12-25).

**Title:** esp_systimer: loading a counter restarts the periodic alarms, so the ticks of both ESP32-S3 cores fire at the same instant

**Body:**

`esp_systimer_comparator_reprogram()` (hw/timer/esp_systimer.c, esp-develop) programs a comparator in period mode for "now + period" on every call, also from
`esp_systimer_load_counter()`. The ESP32-S3 TRM (11.4.2) says that the alarms come when the count reaches t1 + n * period, t1 being the count when the period started:
the target does not move when the counter is loaded.

ESP-IDF depends on it. `vSystimerSetup()` starts core 0's alarm, moves the counter on by half a period and then starts core 1's alarm ("SysTick of core 0 and core 1 are
shifted by half of period"). In QEMU both ticks fire within 1 us of each other. A task on core 1 that waits one tick then sleeps two of them about every tenth time.

Two smaller points in the same file: a counter that is not enabled goes on counting at the next `reprogram()`, and `TICKS_TO_NS()` rounds down, so that the interrupt can come
before the counter has reached the target.

Fix used in Simora: the comparator keeps its next target as a count, set when the period is loaded, the mode is chosen or the comparator is enabled; an alarm adds one period.
Measured with ESP-IDF 5.x on `-machine esp32s3`: ticks 5.0 ms apart instead of 0.001 ms; 0 late rounds in 1000 instead of 41 to 101, as on `-machine esp32`.
