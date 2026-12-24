// Thermostat with a display: the heater relay closes below 20 C and opens above 21 C, so it does not chatter.
// SHT3x sensor and SSD1306 display on I2C. Pins come from include/pins.h, written from the parts you add.
#include <verino.h>
#include <sht3x.h>
#include <ssd1306.h>
#include "pins.h"

vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Sht3x room{i2c, pins::ROOM_ADDR};
Ssd1306 oled{i2c, pins::OLED_ADDR};
vr::Pin heater{pins::HEATER, vr::Output};
constexpr float kOn = 20.0f, kOff = 21.0f;

VR_APP() {
  if (!vr::begin(room)) vr::log::error("SHT3x missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  bool heat = false;
  vr::Every tick{1000};
  for (;;) {
    if (tick) {
      if (auto m = room.read()) {
        const float t = m->temperature_c;
        if (t < kOn) heat = true;
        if (t > kOff) heat = false;
        heater.write(heat);
        oled.clear();
        oled.set_text_size(3); oled.set_cursor(0, 0); oled.printf("%.1fC", t);
        oled.set_text_size(1); oled.set_cursor(0, 40); oled.print(heat ? "heating" : "warm enough");
        if (!oled.display()) vr::log::warn("SSD1306 does not answer");
        vr::log::info("room %.1f C, heater %s", t, heat ? "on" : "off");
      } else {
        heater.write(heat = false);              // no reading: no heat
        vr::log::warn("SHT3x read failed, heater off");
      }
    }
    vr::delay_ms(5);
  }
}
