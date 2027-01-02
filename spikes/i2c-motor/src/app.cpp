// Simora 6/04d firmware: a motor behind a DRV8830. Forward at 3 V, brake, reverse at 2 V, and so on; when FAULTn goes low
// it says why, stops the motor for 300 ms and tries again.
#include <verino.h>
#include <drv8830.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 4, 5};   // I2C0: SDA GPIO4, SCL GPIO5
constexpr vr::PinId kFault = 3;
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
constexpr vr::PinId kFault = 27;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
constexpr vr::PinId kFault = 19;   // PB3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
constexpr vr::PinId kFault = 14;   // PA14
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1: SDA GPIO1_IO17, SCL GPIO1_IO16
constexpr vr::PinId kFault = 3;   // GPIO1_IO03
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
constexpr vr::PinId kFault = 1 * 32 + 10;   // P1.10
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
constexpr vr::PinId kFault = 1 * 16 + 1;                // PB1
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
constexpr vr::PinId kFault = 1 * 16 + 1;                // PB1
#endif
vr::I2c i2c{kI2c};
vr::Pin fault{kFault, vr::InputPullup};
Drv8830 motor{i2c, 0x60};

void run(const char* what, int mv, uint32_t ms) {
  vr::log::info("%s", what);
  if (!(mv ? motor.drive_mv(mv) : motor.brake())) vr::log::error("no answer from the motor driver");
  for (const uint32_t t0 = vr::millis(); vr::millis() - t0 < ms; vr::delay_ms(5)) {
    if (fault.read()) continue;
    const auto f = motor.faults();
    if (!f) continue;
    vr::log::warn("FAULT current %d short %d hot %d supply %d", f->current, f->short_circuit, f->hot, f->undervoltage);
    motor.coast();
    motor.clear_faults();
    vr::delay_ms(300);
    vr::log::info("RETRY");
    motor.drive_mv(mv);
  }
}
}  // namespace

VR_APP() {
  if (!vr::begin(motor)) vr::log::fatal("no motor driver");
  for (;;) {
    run("FORWARD", 5000, 2000);
    run("BRAKE", 0, 600);
    run("REVERSE", -2000, 800);
    run("BRAKE", 0, 600);
  }
}
