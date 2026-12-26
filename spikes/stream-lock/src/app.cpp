// ESP-IDF's adc_continuous_start() keeps a mutex while the stream runs. FreeRTOS takes an inherited priority back only when a task holds no
// mutex any more: if the application's task owns that one, it stays at the priority of the task that once waited for another mutex.
// Task "high" (10) waits for a mutex the application (1) holds: 10 while it waits, 1 again afterwards. The stream gives 20000 samples a second.
// With -DHELD the application holds a second mutex for good, as ESP-IDF's was held: the priority stays at 10.
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <verino.h>
#include <verino_rtos.h>

vr::AnalogStream stream{0, vr::khz(20)};
static SemaphoreHandle_t m;
vr::Task<2048> high{"high", 10, [] { xSemaphoreTake(m, portMAX_DELAY); xSemaphoreGive(m); for (;;) vr::delay_ms(1000); }};

VR_APP() {
  m = xSemaphoreCreateMutex();
#ifdef HELD
  xSemaphoreTake(xSemaphoreCreateMutex(), portMAX_DELAY);
#endif
  uint16_t raw[64];
  while (stream.read(raw, 64)) {}
  uint32_t n = 0;
  for (const uint32_t t0 = vr::millis(); vr::millis() - t0 < 1000;) n += stream.read(raw, 64);
  const unsigned before = uxTaskPriorityGet(nullptr);
  xSemaphoreTake(m, portMAX_DELAY);
  high.start();
  vr::delay_ms(50);
  const unsigned during = uxTaskPriorityGet(nullptr);
  xSemaphoreGive(m);
  vr::delay_ms(50);
  vr::log::info("samples %u", unsigned(n));
  vr::log::info("priority %u, waited for %u, after %u", before, during, unsigned(uxTaskPriorityGet(nullptr)));
}
