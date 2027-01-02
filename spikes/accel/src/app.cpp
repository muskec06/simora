// Simora S1-05 firmware: LIS3DH on I2C with the data-ready interrupt on INT1. Each interrupt sets a flag;
// the main loop reads the sample and logs "ACC x y z" in mg. After the first sample the firmware also
// reports the range it configured.
#include <verino.h>
#include <lis3dh.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5)
constexpr vr::I2cBus kI2c{0, 4, 5};
constexpr vr::PinId kInt1 = 3;
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 8, 9};
constexpr vr::PinId kInt1 = 4;
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
constexpr vr::PinId kInt1 = 4;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
constexpr vr::PinId kInt1 = 19;   // PB3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
constexpr vr::PinId kInt1 = 14;   // PA14
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
constexpr vr::PinId kInt1 = 3;           // GPIO1_IO03
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
constexpr vr::PinId kInt1 = 1 * 32 + 3;   // P1.03
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
constexpr vr::PinId kInt1 = 3;                           // PA3 (EXTI line 3, port A: Renode only models port A)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
constexpr vr::PinId kInt1 = 3;                           // PA3 (EXTI line 3, port A: Renode only models port A)
#endif
vr::I2c i2c{kI2c};
Lis3dh acc{i2c, 0x18, Lis3dh::Range::g4, 100};
vr::Pin int1{kInt1, vr::Input};
volatile unsigned g_irqs = 0;
}  // namespace

VR_APP() {
  if (!vr::begin(acc)) vr::log::fatal("LIS3DH missing");
  lis3dh_ctrl_reg3_t c3{};
  c3.i1_zyxda = 1;                    // data ready on INT1
  lis3dh_pin_int1_config_set(acc.ctx(), &c3);
  int1.on_rising([] { g_irqs = g_irqs + 1; });
  vr::log::info("ACC ready range 4g");
  unsigned seen = 0;
  for (;;) {
    if (g_irqs != seen) {
      seen = g_irqs;
      if (auto m = acc.read())
        vr::log::info("ACC %d %d %d irq %u", int(m->x_mg), int(m->y_mg), int(m->z_mg), seen);
    }
    vr::delay_ms(5);
  }
}
