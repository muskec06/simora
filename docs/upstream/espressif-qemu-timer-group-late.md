# espressif/qemu: general-purpose timers lose time when their callback runs late; on the ESP32 the alarm can stop for good

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-12-26).

**Title:** esp_timg / esp32_timg: an auto-reloaded alarm starts its next period at the callback, not at the alarm; ESP32: an alarm that has passed never fires

**Body:**

`esp_t0_cb()` (`hw/timer/esp_timg.c`) and `esp32_timg_timer_cb()` (`hw/timer/esp32_timg.c`) reload the counter with the virtual time at which the callback runs. The callback
runs after the alarm's time, so every period grows by the delay. A 1 kHz gptimer beside Ethernet, I2C and SPI traffic gave 885 to 974 interrupts a second.

On the ESP32, `esp32_timg_timer_update_alarm()` deletes the timer when the counter has passed the alarm's value. TRM 10.2.3: the alarm is then triggered immediately. An
application that keeps interrupts off for longer than a period enables the alarm with the counter past it, and the timer never fires again:
`gptimer` at 1 kHz with auto-reload, then a critical section of 2.5 ms.

Fix used in Simora: the counter goes on from the alarm's own time, and an alarm whose value has passed fires at once.
