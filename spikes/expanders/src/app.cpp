// Simora firmware: three I/O expanders, each with an input (pin 1, a button to GND) and an output (pin 0, a lamp).
// On every change of an input it prints "<chip> down|up" and drives that chip's lamp: on while the button is down.
#include <verino.h>
#include <mcp23008.h>
#include <mcp23s17.h>
#include <pca9555.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 4, 5};
constexpr vr::SpiBus kSpi{2, 6, 7, 2};
constexpr vr::PinId kCs = 10;
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kCs = 5;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kCs = 3;   // PA3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kCs = 18;   // PA18
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1: SDA GPIO1_IO17, SCL GPIO1_IO16
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14, MISO GPIO3_IO15
constexpr vr::PinId kCs = 4;   // GPIO1_IO04
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kCs = 1 * 32 + 12;   // P1.12
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // PA5 SCK, PA7 MOSI, PA6 MISO
constexpr vr::PinId kCs = 0 * 16 + 4;                          // PA4
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};          // PB7 SDA, PB6 SCL
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // PA5 SCK, PA7 MOSI, PA6 MISO
constexpr vr::PinId kCs = 0 * 16 + 4;                          // PA4
#endif
vr::I2c i2c{kI2c};
vr::Spi spi{kSpi};
Mcp23008 a{i2c, 0x20};
Pca9555 b{i2c, 0x21};
Mcp23s17 c{spi, kCs};

template <class Chip>
void follow(Chip& chip, int& last) {
  const auto level = chip.read(1);
  if (!level || int(*level) == last) return;
  last = *level;
  chip.write(0, !*level);
  vr::log::info("%s %s", Chip::kName, *level ? "up" : "down");
}
}  // namespace

VR_APP() {
  if (!vr::begin(a) || !vr::begin(b) || !vr::begin(c)) vr::log::fatal("an expander is missing");
  a.mode(0, Mcp23008::Mode::Output);
  a.mode(1, Mcp23008::Mode::InputPullup);
  b.mode(0, Pca9555::Mode::Output);
  c.mode(0, Mcp23s17::Mode::Output);
  c.mode(1, Mcp23s17::Mode::InputPullup);
  int la = -1, lb = -1, lc = -1;
  for (;;) {
    follow(a, la);
    follow(b, lb);
    follow(c, lc);
    vr::delay_ms(5);
  }
}
