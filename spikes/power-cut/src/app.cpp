// Simora firmware: what is left when the power goes while the settings are being written (scenario step `power: cycle`).
// One counter goes to the key "a", then to "b", then to a 24LC256, as fast as it goes. The EEPROM has it in two pages in
// turn, each with its complement: the bytes of an interrupted write cycle are lost, the page before is not. At every start:
//   "BOOT <n> a <a> b <b> eeprom <e> <whole|torn>"   whole: a and b are the last write or the one before, as they must be when a
//                                                    write either happened or did not; the EEPROM has b or the one before
//   "RAM kept"                                       a word outside .bss still has its mark: that was no loss of power
#include <verino.h>
#include <verino_settings.h>
#include <eeprom24.h>
#if defined(ESP_PLATFORM)
#include <esp_attr.h>
#include <esp_system.h>
#else
#define RTC_NOINIT_ATTR __attribute__((section(".noinit")))
#endif

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::I2cBus kI2c{0, 4, 5};
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // STM32 I2C1: PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
Eeprom24 eeprom{i2c};
struct Slot { uint32_t n, check; };
constexpr uint32_t kPage = 64;
RTC_NOINIT_ATTR volatile uint32_t mark;
constexpr uint32_t kMark = 0x5AFEC0DE;
}  // namespace

VR_APP() {
  vr::Settings s{"cut"};
  const unsigned boot = s.get<unsigned>("boot").value_or(0) + 1;
  const unsigned a = s.get<unsigned>("a").value_or(0), b = s.get<unsigned>("b").value_or(0);
  uint32_t e = 0;
  bool read = eeprom.begin();
  for (uint32_t page = 0; page < 2; ++page) {
    Slot slot{};
    read = read && eeprom.read(page * kPage, slot);
    if (slot.check == ~slot.n && slot.n > e) e = slot.n;
  }
  if (mark == kMark) vr::log::info("RAM kept");
  mark = kMark;
  const bool whole = read && (a == b || a == b + 1) && e <= b && e + 1 >= b;
  vr::log::info("BOOT %u a %u b %u eeprom %u %s", boot, a, b, unsigned(e), whole ? "whole" : "torn");
#if defined(ESP_PLATFORM)
  vr::log::info("REASON %s", esp_reset_reason() == ESP_RST_POWERON ? "power-on" : "other");
#endif
  vr::Err stored = s.set("boot", boot);
  bool ok = true;
  for (uint32_t n = b + 1; ok && stored == vr::Err::Ok; ++n) {
    stored = s.set("a", unsigned(n));
    if (stored == vr::Err::Ok) stored = s.set("b", unsigned(n));
    ok = eeprom.write(n % 2 * kPage, Slot{uint32_t(n), ~uint32_t(n)});
    if (n % 20 == 0) vr::log::info("wrote %u", unsigned(n));
    vr::delay_ms(1);
  }
  vr::log::error("a write failed: settings %u, EEPROM %u", unsigned(stored), ok);
  for (;;) vr::delay_ms(1000);
}
