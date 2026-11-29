// Simora S3-04 showcase on the ESP32-C3: a small climate node. BME280 and SSD1306 on I2C0 (GPIO4/5), an
// 8-LED WS2812 bar on GPIO8 (the C3 DevKitM's own LED pin) that shows the temperature, a fan driven by PWM
// on GPIO3 whose duty follows the temperature, and the BOOT button (GPIO9) that flips the display page.
// Built with Simora's build base: python -m simora build spikes/demo -e esp32c3 --base --out spikes/demo/.pio/build/esp32c3
#include <verino.h>
#include <bme280.h>
#include <ssd1306.h>
#include <ws2812.h>

namespace {
constexpr vr::I2cBus kI2c{0, 4, 5};
vr::I2c i2c{kI2c};
Bme280 env{i2c, 0x76};
Ssd1306 oled{i2c, 0x3C};
Ws2812<8> bar{8};
vr::Pwm fan{3, 25000};   // 25 kHz, as a real fan; live sessions get duty and period, not edges
vr::Pin button{9, vr::InputPullup};
volatile bool flip = false;
unsigned page = 0;

Rgb heat(float t) {   // 15 C blue .. 35 C red
  float k = (t - 15.0f) / 20.0f;
  k = k < 0 ? 0 : (k > 1 ? 1 : k);
  return {uint8_t(255 * k), uint8_t(60 * (1 - (k > .5f ? (k - .5f) * 2 : (.5f - k) * 2))), uint8_t(255 * (1 - k))};
}
}  // namespace

VR_APP() {
  if (!vr::begin(env)) vr::log::fatal("BME280 missing");
  if (!vr::begin(oled)) vr::log::fatal("SSD1306 missing");
  if (!vr::begin(bar)) vr::log::fatal("LED bar missing");
  button.on_falling([] { flip = true; });
  vr::Every tick{1000};
  for (;;) {
    bool redraw = false;
    if (flip) { flip = false; page ^= 1; redraw = true; vr::log::info("button: page %u", page); }
    if (tick || redraw) {
      auto m = env.read();
      if (!m) { vr::log::warn("BME280 read failed"); continue; }
      float t = m->temperature_c, hpa = m->pressure_pa / 100.0f;
      int duty = int((t - 22.0f) * 80.0f);   // fan from 22 C, full at 34.5 C
      duty = duty < 0 ? 0 : (duty > 1000 ? 1000 : duty);
      fan.set_duty_permille(uint16_t(duty));
      unsigned lit = unsigned((t - 10.0f) / 3.0f);
      for (unsigned i = 0; i < 8; ++i) bar.set(i, i < lit ? heat(t) : Rgb{0, 0, 0});
      bar.show();
      oled.clear();
      if (page == 0) {
        oled.set_text_size(1); oled.set_cursor(0, 0); oled.print("CLIMATE NODE");
        oled.set_text_size(3); oled.set_cursor(0, 16); oled.printf("%.1fC", t);
        oled.set_text_size(1); oled.set_cursor(0, 48); oled.printf("RH %.0f%%  %.0f hPa", m->humidity_pct, hpa);
      } else {
        oled.set_text_size(1); oled.set_cursor(0, 0); oled.print("FAN");
        oled.set_text_size(3); oled.set_cursor(0, 16); oled.printf("%d%%", duty / 10);
        oled.set_text_size(1); oled.set_cursor(0, 48); oled.printf("starts at 22.0C");
      }
      oled.display();
      vr::log::info("T %.1f C  RH %.0f %%  P %.1f hPa  fan %d %%", t, m->humidity_pct, hpa, duty / 10);
    }
    vr::delay_ms(5);
  }
}
