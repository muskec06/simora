// Runs on a battery: a measurement every 5 s and sleep in between; the button wakes the device, which shows the last value for 3 s.
// The workbench's Battery tab says what the rest of the current goes to. Pins come from include/pins.h, which the workbench writes from the parts.
#include <verino.h>
#include <verino_sleep.h>
#include <bme280.h>
#include <ssd1306.h>
#include "pins.h"

vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
Ssd1306 oled{i2c, pins::OLED_ADDR};
vr::I2cDevice panel{i2c, pins::OLED_ADDR};
vr::Pin button{pins::SHOW, vr::InputPullup};

constexpr uint32_t kEvery = 5000, kShow = 3000;

void display(bool on) {   // off: 20 uA at most; an empty picture would still take almost a milliampere
  const uint8_t cmd[] = {0x00, uint8_t(on ? 0xAF : 0xAE)};
  panel.write(cmd, sizeof cmd);
}

VR_APP() {
  if (!vr::begin(env)) vr::log::error("BME280 missing");
  if (!vr::begin(oled)) vr::log::error("SSD1306 missing");
  display(false);
  float last = 0;
  for (;;) {
    if (!button.read()) {
      oled.clear();
      oled.set_text_size(2);
      oled.set_cursor(0, 24);
      oled.printf("%.1f C", last);
      oled.display();
      display(true);
      vr::log::info("showing %.1f C for %u s", last, unsigned(kShow / 1000));
      vr::delay_ms(10);          // the line leaves the UART before the clocks stop
      vr::sleep::light(kShow);   // the display keeps its picture while the chip sleeps
      display(false);
    }
    if (auto m = env.read()) {
      last = m->temperature_c;
      vr::log::info("T %.1f C", last);
    } else {
      vr::log::error("BME280 does not answer");
    }
    vr::delay_ms(10);
    vr::sleep::light(kEvery, pins::SHOW, false);   // up to 5 s, or until the button is pressed
  }
}
