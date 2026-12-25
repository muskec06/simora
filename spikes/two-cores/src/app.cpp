// Simora phase 25/02 firmware: core 1 samples, core 0 computes. The sampling task sleeps one tick at most (10 ms) and looks at the clock: how
// long did it wait, how long since the last round? A sensor's queue that holds 19 ms may never overflow. LOAD_MS: a task above it on core 1
// computes that long.
#include <verino.h>

#include <cmath>

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#ifndef LOAD_MS
#define LOAD_MS 0
#endif

namespace {
volatile int32_t waited, longest, late, rounds, judged;
volatile float sink;

void burn(int64_t us) {
  float x = 1.0f;
  for (const int64_t until = esp_timer_get_time() + us; esp_timer_get_time() < until;)
    for (int i = 0; i < 100; i++) x = x * 1.0001f + 0.1f;
  sink = x;
}

void sample(void*) {
  int64_t last = esp_timer_get_time();
  for (;;) {
    const int64_t from = esp_timer_get_time();
    ulTaskNotifyTake(pdTRUE, 1);
    const int32_t wait = int32_t(esp_timer_get_time() - from);
    // the first wait begins anywhere in a tick, and FreeRTOS wakes a task of core 1 at that core's own tick: up to 15 ms
    if (rounds && wait > waited) waited = wait;
    float x = 0.5f;   // what a window costs: 270 samples each 10 ms
    for (int i = 0; i < 270; i++) x += sinf(x * float(i));
    sink = x;
    const int64_t now = esp_timer_get_time();
    const int32_t gap = int32_t(now - last);
    last = now;
    if (gap > longest) longest = gap;
    if (gap > 19000) late = late + 1;
    rounds = rounds + 1;
  }
}

void compute(void*) {   // core 0: a judgement now and then, sleeps in between
  for (;;) {
    float x = 1.0f;
    for (int i = 0; i < 60000; i++) x += sinf(x);
    sink = x;
    judged = judged + 1;
    vTaskDelay(1 + judged % 7);
  }
}

#if LOAD_MS
void hog(void*) {
  for (;;) {
    burn(LOAD_MS * 1000);
    vTaskDelay(20);
  }
}
#endif
}  // namespace

VR_APP() {
  xTaskCreatePinnedToCore(sample, "sample", 4096, nullptr, 15, nullptr, 1);
  xTaskCreatePinnedToCore(compute, "compute", 4096, nullptr, 1, nullptr, 0);
#if LOAD_MS
  xTaskCreatePinnedToCore(hog, "hog", 4096, nullptr, 18, nullptr, 1);
#endif
  for (int s = 1;; s++) {
    vTaskDelay(pdMS_TO_TICKS(1000));
    vr::log::info("second %d at %d ms: waited %d us, longest %d us, late %d, rounds %d, judged %d", s, int(esp_timer_get_time() / 1000), int(waited), int(longest), int(late), int(rounds), int(judged));
  }
}
