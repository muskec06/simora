// i.MX RT1064 EVK: BME280 and SSD1306 on LPI2C1 (D14 SDA, D15 SCL), the user LED (D4) on above 28 C, and button SW8
// that flips the display page. Every pin comes from include/pins.h, which the workbench writes from the parts you add.
// Simora workbench template: edit freely, then Build & run.
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>
#include "pins.h"

namespace {
vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
Ssd1306 oled{i2c, pins::OLED_ADDR};
vr::Pin led{pins::USER_LED, vr::Output};
vr::Pin button{pins::SW8, vr::InputPullup};
volatile bool flip = false;
unsigned page = 0;
}  // namespace

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  button.on_falling([] { flip = true; });
  vr::Every sample{1000};
  for (;;) {
    bool redraw = false;
    if (flip) { flip = false; page ^= 1; redraw = true; vr::log::info("button: page %u", page); }
    if (sample || redraw) {
      auto m = env.read();
      if (!m) { vr::log::warn("BME280 read failed"); continue; }
      led.write(m->temperature_c <= 28.0f);   // active low: on above 28 C
      vr::log::info("T %.1f C  RH %.0f %%", m->temperature_c, m->humidity_pct);
      oled.clear();
      oled.set_text_size(2); oled.set_cursor(0, 0);
      if (page == 0) oled.printf("%.1f C", m->temperature_c); else oled.printf("RH %.0f%%", m->humidity_pct);
      if (!oled.display()) vr::log::warn("SSD1306 does not answer");
    }
    vr::delay_ms(5);
  }
}
