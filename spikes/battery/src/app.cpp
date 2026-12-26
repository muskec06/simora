// Every two seconds a BME280 measurement (forced mode), 50 ms of work and 1.9 s of rest: light sleep, or with DEEP deep sleep and a new start.
// DISPLAY: an SSD1306 with every pixel lit during the work, off during the rest.
// What people forget: FORGOT waits with a delay where it could sleep, NORMAL_MODE leaves the sensor measuring without a pause, LEFT_ON the display on.
#include <verino.h>
#include <verino_sleep.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr vr::I2cBus kI2c{0, 4, 5};   // I2C0: SDA GPIO4, SCL GPIO5
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
vr::I2cDevice sensor{i2c, 0x76};

#if defined(DISPLAY)
vr::I2cDevice oled{i2c, 0x3C};
void display(bool on) {
  const uint8_t start[] = {0x00, 0x8D, 0x14, 0xA5, 0xAF}, stop[] = {0x00, 0xAE};   // charge pump, all pixels lit, on; off
  if (on) oled.write(start, sizeof start); else oled.write(stop, sizeof stop);
}
#endif

void work(uint32_t ms) {
  const uint32_t t0 = vr::micros();
  while (vr::micros() - t0 < ms * 1000u) {
    for (int i = 0; i < 500; ++i) __asm__ volatile("nop");   // reading a timer is slow in a simulator
  }
}

void measure() {
  sensor.write_reg(0xF2, 0x01);
#if defined(NORMAL_MODE)
  sensor.write_reg(0xF5, 0x00);   // 0.5 ms between two measurements
  sensor.write_reg(0xF4, 0x27);
#else
  sensor.write_reg(0xF4, 0x25);   // one measurement, then the sensor sleeps
#endif
  vr::delay_ms(20);   // whole ticks of 10 ms on the ESP32-C3
  uint8_t raw[8];
  if (sensor.read_reg(0xF7, raw, sizeof raw) != vr::Err::Ok || raw[0] == 0x80) vr::log::error("BATTERY no measurement");
}
}  // namespace

VR_APP() {
  if (i2c.begin() != vr::Err::Ok) vr::log::fatal("BATTERY I2C");
  for (;;) {
#if defined(DISPLAY)
    display(true);
#endif
    measure();
    work(50);
#if defined(DISPLAY) && !defined(LEFT_ON)
    display(false);
#endif
    vr::log::info("BATTERY measured");
    vr::delay_ms(10);  // the line leaves the UART
#if defined(FORGOT)
    vr::delay_ms(1900);
#elif defined(DEEP)
    vr::sleep::deep(1900);
#else
    vr::sleep::light(1900);
#endif
  }
}
