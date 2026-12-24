// An ESP32 module on your own PCB, or a small board such as the XIAO. BME280 and SSD1306 on I2C; every pin comes
// from include/pins.h, which the workbench writes from the parts you add (the pin solver keeps to the pins there are).
// Simora workbench template: edit freely, then Build & run.
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>
#include "pins.h"

namespace {
vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
Ssd1306 oled{i2c, pins::OLED_ADDR};
}  // namespace

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    auto m = env.read();
    if (!m) continue;
    vr::log::info("T %.1f C  RH %.0f %%", m->temperature_c, m->humidity_pct);
    oled.clear();
    oled.set_text_size(2); oled.set_cursor(0, 0); oled.printf("%.1f C", m->temperature_c);
    oled.set_text_size(1); oled.set_cursor(0, 24); oled.printf("RH %.0f%%", m->humidity_pct);
    if (!oled.display()) vr::log::warn("SSD1306 does not answer");
  }
}
