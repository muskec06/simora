// NuMaker-M032SE: BME280 and SSD1306 on I2C0 (D14 SDA, D15 SCL) and the red LED (PB14), on above 28 C. The board has no button: add one under
// Parts to try inputs. Every pin comes from include/pins.h, which the workbench writes from the parts you add.
// Simora workbench template: edit freely, then Build & run.
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>
#include "pins.h"

namespace {
vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
Ssd1306 oled{i2c, pins::OLED_ADDR};
vr::Pin led{pins::LEDR1, vr::Output};
}  // namespace

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  vr::Every sample{1000};
  for (;;) {
    if (sample) {
      auto m = env.read();
      if (!m) { vr::log::warn("BME280 read failed"); continue; }
      led.write(m->temperature_c <= 28.0f);   // active low: on above 28 C
      vr::log::info("T %.1f C  RH %.0f %%", m->temperature_c, m->humidity_pct);
      oled.clear();
      oled.set_text_size(2); oled.set_cursor(0, 0);
      oled.printf("%.1f C", m->temperature_c);
      oled.set_cursor(0, 24);
      oled.printf("RH %.0f%%", m->humidity_pct);
      if (!oled.display()) vr::log::warn("SSD1306 does not answer");
    }
    vr::delay_ms(5);
  }
}
