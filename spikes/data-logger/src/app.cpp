// Simora firmware: a small data logger with Verino's MAX31865, ADS1220 and W25Q drivers on one SPI bus and the MAX17048 on I2C.
// Every second a record goes to the flash and is read back from there: "RTD <t> C <r> ohm" or "RTD fault <n>", "BRIDGE <mV> mV", "BAT <V> V <%> % <%/h> %/h",
// "LOW BATTERY" once, and "LOG <n> records" with what the flash holds. Before that, at start: "FLASH <KiB> KiB, <n> records from before".
#include <verino.h>
#include <ads1220.h>
#include <max17048.h>
#include <max31865.h>
#include <w25q.h>

namespace {
struct Pins { vr::I2cBus i2c; vr::SpiBus spi; vr::PinId rtd, adc, flash; };
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr Pins kPins{{0, 4, 5}, {2, 6, 7, 2}, 10, 3, 1};
#elif defined(ESP_PLATFORM)
constexpr Pins kPins{{0, 21, 22}, {3, 18, 23, 19}, 5, 25, 26};
#elif defined(VR_BACKEND_NUMICRO)
constexpr Pins kPins{{0, 32, 33}, {0, 2, 0, 1}, 3, 4, 5};   // I2C0: SDA PC0, SCL PC1; SPI0: SCK PA2, MOSI PA0, MISO PA1; PA3, PA4, PA5
#elif defined(VR_BACKEND_SAMD21)
constexpr Pins kPins{{3, 22, 23}, {4, 43, 42, 12}, 18, 7, 6};   // SERCOM3: SDA PA22, SCL PA23; SERCOM4: SCK PB11, MOSI PB10, MISO PA12; PA18, PA7, PA6
#elif defined(VR_BACKEND_MCUX)   // LPI2C1; LPSPI1 on GPIO_SD_B0; GPIO1_IO04, GPIO1_IO05, GPIO1_IO06
constexpr Pins kPins{{1, 17, 16}, {1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15}, 4, 5, 6};
#elif defined(VR_BACKEND_NRF52)   // P0.26, P0.27; P1.15, P1.13, P1.14; P1.12, P1.11, P1.10
constexpr Pins kPins{{0, 26, 27}, {3, 32 + 15, 32 + 13, 32 + 14}, 32 + 12, 32 + 11, 32 + 10};
#elif defined(STM32G4xx)          // PB9, PB8; PA5, PA7, PA6; PA4, PB0, PB1
constexpr Pins kPins{{1, 16 + 9, 16 + 8}, {1, 5, 7, 6}, 4, 16 + 0, 16 + 1};
#else                             // PB7, PB6
constexpr Pins kPins{{1, 16 + 7, 16 + 6}, {1, 5, 7, 6}, 4, 16 + 0, 16 + 1};
#endif
vr::I2c i2c{kPins.i2c};
vr::Spi spi{kPins.spi};
Max31865 rtd{spi, kPins.rtd};                                                 // PT100, 430 ohm
Ads1220 bridge{spi, kPins.adc, Ads1220::Gain::x128};                          // 2.048 V / 128 = 16 mV
W25q flash{spi, kPins.flash};
Max17048 gauge{i2c};

struct Record { uint32_t number; float temperature_c, ohm, bridge_mv; uint32_t fault; };
constexpr uint32_t kPerSector = W25q::kSector / sizeof(Record);

uint32_t count_records() {
  for (uint32_t n = 0; n < kPerSector; ++n) {
    uint32_t number = 0;
    if (!flash.read(n * sizeof(Record), number)) return 0;
    if (number != n + 1) return n;       // erased, or not ours
  }
  return kPerSector;
}
}  // namespace

VR_APP() {
  if (!vr::begin(rtd) || !vr::begin(bridge) || !vr::begin(flash) || !vr::begin(gauge) || !gauge.set_low_alert(15))
    vr::log::fatal("a part is missing");
  uint32_t n = count_records();
  vr::log::info("FLASH %u KiB, %u records from before", unsigned(flash.size() / 1024), unsigned(n));
  if (n == 0 || n == kPerSector) {
    if (!flash.erase(0, W25q::kSector)) vr::log::fatal("erase failed");
    n = 0;
  }
  bool warned = false;
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    const auto t = rtd.read();
    const auto mv = bridge.read_diff_mv(Ads1220::Pair::a0a1);
    if (t && mv && n < kPerSector) {
      const Record r{n + 1, t->temperature_c, t->resistance_ohm, *mv, uint32_t(t->fault)};
      Record back{};
      if (flash.write(n * sizeof r, r) && flash.read(n * sizeof r, back) && back.number == n + 1) {
        ++n;
        if (back.fault) vr::log::info("RTD fault %u", unsigned(back.fault));
        else vr::log::info("RTD %.1f C %.2f ohm", back.temperature_c, back.ohm);
        vr::log::info("BRIDGE %.4f mV", back.bridge_mv);
        vr::log::info("LOG %u records", unsigned(n));
      } else {
        vr::log::error("flash write failed");
      }
    }
    if (auto b = gauge.read()) vr::log::info("BAT %.3f V %.1f %% %.1f %%/h", b->voltage_v, b->charge_pct, b->rate_pct_h);
    if (!warned && gauge.low_battery().value_or(false)) {
      vr::log::warn("LOW BATTERY");
      warned = gauge.clear_alert();
    }
  }
}
