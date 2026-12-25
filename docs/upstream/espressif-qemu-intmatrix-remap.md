# espressif/qemu: ESP32 and ESP32-S3 interrupt matrix leaves a CPU line high when its source is mapped away

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-12-25).

**Title:** esp32_intc / esp32s3_intc: remapping an asserted interrupt source does not update the CPU line; ESP-IDF apps can crash after esp_restart()

**Body:**

`esp32_intmatrix_write()` only stores the new map entry, and `esp32_intmatrix_irq_handler()` drives the line the source is mapped to at that moment. When a source is high
while it is mapped to another line, the old CPU line stays high, and its later falling edge goes to the new line. Two sources on one line also overwrite each other's level.

ESP-IDF maps every source away at start-up. A software reset leaves the peripherals running, so an esp_timer alarm (LACT) can be pending at that moment. Its old CPU line then
stays high, and `esp_intr_alloc()` in `esp_timer_impl_init()` enables that line: `timer_alarm_isr()` runs before the alarm handler is set and jumps to 0
(`Guru Meditation Error: Core 0 panic'ed (InstrFetchProhibited)`, PC 0), at every restart from then on.

Seen with ESP-IDF 6.1 on `-machine esp32`: an app that calls `esp_restart()` after an OTA download, 2 of 2 runs. The ESP32-C3 model (`esp32c3_intmatrix.c`) is right.

Fix used in Simora: the matrix keeps the level of each source; a CPU line is the OR of the sources mapped to it, worked out again when a level or the map changes.
