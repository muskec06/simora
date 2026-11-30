# espressif/qemu: SYSTIMER counter runs slow when read often

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-11-30).

**Title:** esp_systimer: counter loses the fraction of a tick at every read, runs slow when polled

**Body:**

`esp_systimer_update_counter()` (hw/timer/esp_systimer.c, esp-develop) converts the virtual time since the
last update into ticks with an integer division and then sets `counter->base = now`:

```c
const int64_t ticks = (elapsed_ns * (ESP_SYSTIMER_CNT_CLK / 1000000)) / 1000;
counter->value = (counter->value + ticks) & ESP_SYSTIMER_52BIT_MASK;
counter->base = now;
```

At 16 MHz one tick is 62.5 ns. Every update drops up to one tick of elapsed time, and the counter is updated on
every read of the value registers. Firmware that polls `esp_timer_get_time()` in a tight loop therefore sees
the counter fall behind virtual time; the loss depends on how often it reads, not on how much time passes.

Seen on the ESP32-C3 machine with `-icount`: a GPIO input pulse scheduled to last exactly 8.824 ms of virtual
time (an HC-SR04 echo for 150 cm) measured 8.62 ms with a loop of `gpio_get_level()` + `esp_timer_get_time()`
(about 2.3 % slow). The same firmware on the ESP32 machine (FRC/timer group based esp_timer) measures it
exactly.

Suggested fix: carry the remainder to the next update (and clear it when the counter is loaded):

```c
/* ESPSysTimerCounter: int64_t rem;  ns x CNT_PER_US not yet counted */
const int64_t scaled = elapsed_ns * (ESP_SYSTIMER_CNT_CLK / 1000000) + counter->rem;
const int64_t ticks = scaled / 1000;
counter->rem = scaled % 1000;
counter->value = (counter->value + ticks) & ESP_SYSTIMER_52BIT_MASK;
counter->base = now;
```

With this change the pulse measures 8.824 ms (150.0 cm) and the timer-based tests we run on the C3 machine
(light and deep sleep wake-up, I2C sensors, DHT22 bit timing) still pass.
