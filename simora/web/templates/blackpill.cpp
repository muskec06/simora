// Climate node on the BlackPill F411: BME280 and SSD1306 on I2C1 (PB7 SDA, PB6 SCL), the user LED on PC13
// that lights while the temperature is above 28 C, and the KEY button (PA0) that flips the display page.
// Simora workbench template: edit freely, then Build & run.
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>

namespace {
constexpr vr::PinId pin(char port, int n) { return vr::PinId((port - 'A') * 16 + n); }
constexpr vr::I2cBus kI2c{1, pin('B', 7), pin('B', 6)};
vr::I2c i2c{kI2c};
Bme280 env{i2c, 0x76};
Ssd1306 oled{i2c, 0x3C};
vr::Pin led{pin('C', 13), vr::Output};
vr::Pin button{pin('A', 0), vr::InputPullup};
volatile bool flip = false;
unsigned page = 0;
}  // namespace

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  button.on_falling([] { flip = true; });
  vr::Every tick{1000};
  for (;;) {
    bool redraw = false;
    if (flip) { flip = false; page ^= 1; redraw = true; vr::log::info("button: page %u", page); }
    if (tick || redraw) {
      auto m = env.read();
      if (!m) { vr::log::warn("BME280 read failed"); continue; }
      float t = m->temperature_c, hpa = m->pressure_pa / 100.0f;
      led.write(t <= 28.0f);   // PC13 LED is active low: on above 28 C
      oled.clear();
      oled.set_text_size(1); oled.set_cursor(0, 0); oled.print(page == 0 ? "CLIMATE NODE" : "AIR");
      oled.set_text_size(3); oled.set_cursor(0, 16);
      if (page == 0) oled.printf("%.1fC", t); else oled.printf("%.0f%%", m->humidity_pct);
      oled.set_text_size(1); oled.set_cursor(0, 48); oled.printf("%.0f hPa", hpa);
      if (!oled.display()) vr::log::warn("SSD1306 does not answer");
      vr::log::info("T %.1f C  RH %.0f %%  P %.1f hPa", t, m->humidity_pct, hpa);
    }
    vr::delay_ms(5);
  }
}
