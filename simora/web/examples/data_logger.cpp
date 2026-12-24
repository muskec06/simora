// Data logger: a BME280 reading every second, the last 10 minutes kept in RAM; the button prints count, minimum,
// maximum and average. Pins come from include/pins.h, which the workbench writes from the parts you add.
#include <verino.h>
#include <bme280.h>
#include "pins.h"

vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
vr::Pin button{pins::REPORT, vr::InputPullup};
volatile bool asked = false;

constexpr size_t kKeep = 600;
int16_t kept[kKeep];             // hundredths of a degree: 1200 bytes for 600 readings
size_t next_slot = 0, count = 0;

void report() {
  if (count == 0) return vr::log::info("nothing logged yet");
  int32_t sum = 0;
  int16_t lo = kept[0], hi = kept[0];
  for (size_t i = 0; i < count; i++) {
    sum += kept[i];
    if (kept[i] < lo) lo = kept[i];
    if (kept[i] > hi) hi = kept[i];
  }
  vr::log::info("%u readings, min %.1f C, max %.1f C, average %.1f C", unsigned(count), lo / 100.0, hi / 100.0,
                sum / 100.0 / count);
}

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  button.on_falling([] { asked = true; });
  vr::Every tick{1000};
  for (;;) {
    if (tick) {
      if (auto m = env.read()) {
        kept[next_slot] = int16_t(m->temperature_c * 100 + (m->temperature_c < 0 ? -0.5f : 0.5f));
        next_slot = (next_slot + 1) % kKeep;       // full: the oldest reading goes
        if (count < kKeep) count++;
        vr::log::info("logged %.2f C", m->temperature_c);
      } else {
        vr::log::warn("BME280 read failed");
      }
    }
    if (asked) {
      asked = false;
      report();
    }
    vr::delay_ms(5);
  }
}
