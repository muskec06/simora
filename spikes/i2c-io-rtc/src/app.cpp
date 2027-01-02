// Simora firmware: Verino's MCP23017 and DS3231 drivers on one I2C bus.
// GPA0 (output) toggles every 500 ms; GPB0 (input, pull-up) is logged on change as "GPB0 high|low".
// Once a second: "TIME yyyy-mm-dd hh:mm:ss" and "TEMP <C> C".
#include <verino.h>
#include <mcp23017.h>
#include <ds3231.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 4, 5};   // I2C0: SDA GPIO4, SCL GPIO5
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
Mcp23017 io{i2c, 0x20};
Ds3231 rtc{i2c};
}  // namespace

VR_APP() {
  if (!vr::begin(io) || !vr::begin(rtc)) vr::log::fatal("I2C expander or RTC missing");
  io.mode(0, Mcp23017::Mode::Output);
  io.mode(8, Mcp23017::Mode::InputPullup);
  if (rtc.lost_power()) rtc.set({2026, 1, 1, 0, 0, 0, 4});
  vr::Every blink{500}, second{1000};
  bool led = false;
  int last = -1;
  for (;;) {
    if (blink) { led = !led; io.write(0, led); }
    if (auto b = io.read(8); b && int(*b) != last) {
      last = *b;
      vr::log::info(*b ? "GPB0 high" : "GPB0 low");
    }
    if (second) {
      if (auto t = rtc.now())
        vr::log::info("TIME %04u-%02u-%02u %02u:%02u:%02u", unsigned(t->year), unsigned(t->month), unsigned(t->day),
                      unsigned(t->hour), unsigned(t->minute), unsigned(t->second));
      if (auto c = rtc.temperature_c()) vr::log::info("TEMP %.2f C", *c);
    }
    vr::delay_ms(1);   // the loop is not paced by anything else; the sim bus costs no virtual time
  }
}
