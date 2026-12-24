// Climate node on the nRF52840 DK: BME280 and SSD1306 on I2C0 (P0.26 SDA, P0.27 SCL), LED1 on P0.13
// that lights while the temperature is above 28 C, and button BTN1 (P0.11) that flips the display page.
// Simora workbench template: edit freely, then Build & run.
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>

namespace {
constexpr vr::PinId pin(int port, int n) { return vr::PinId(port * 32 + n); }   // P1.01 is pin(1, 1)
constexpr vr::I2cBus kI2c{0, pin(0, 26), pin(0, 27)};
vr::I2c i2c{kI2c};
Bme280 env{i2c, 0x76};
Ssd1306 oled{i2c, 0x3C};
vr::Pin led{pin(0, 13), vr::Output};
vr::Pin button{pin(0, 11), vr::InputPullup};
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
      led.write(t <= 28.0f);   // LED1 is active low: on above 28 C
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
