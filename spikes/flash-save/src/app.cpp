// Simora phase 24/03 firmware: what `simora stress` finds about flash. Every app counts its starts and keeps the number.
// APP 0: vr::Settings. APP 1: erases the page, then writes it: a power cut in between loses the number.
// APP 2: vr::Settings, and a record of 1000 bytes every 20 ms that wears the flash out.
#include <verino.h>
#include <verino_settings.h>

#ifndef APP
#define APP 0
#endif

#if APP == 1 && defined(ESP_PLATFORM)
#include "esp_partition.h"
namespace {
const esp_partition_t* page() { return esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_PHY, nullptr); }
uint32_t load() {
  uint32_t n = 0;
  esp_partition_read(page(), 0, &n, sizeof n);
  return n == 0xFFFFFFFF ? 0 : n;
}
void save(uint32_t n) {
  esp_partition_erase_range(page(), 0, 4096);
  for (uint32_t t = vr::millis(); vr::millis() - t < 5;) {}   // puts the new page together
  esp_partition_write(page(), 0, &n, sizeof n);
}
}  // namespace
#elif APP == 1
#include "stm32g0xx_hal.h"
namespace {
constexpr uint32_t kPage = 0x0801F800;   // the last page of 128 KB
uint32_t load() {
  const uint32_t n = *reinterpret_cast<const volatile uint32_t*>(kPage);
  return n == 0xFFFFFFFF ? 0 : n;
}
void save(uint32_t n) {
  FLASH_EraseInitTypeDef e = {};
  e.TypeErase = FLASH_TYPEERASE_PAGES;
  e.Banks = FLASH_BANK_1;
  e.Page = 63;
  e.NbPages = 1;
  uint32_t bad = 0;
  HAL_FLASH_Unlock();
  HAL_FLASHEx_Erase(&e, &bad);
  HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD, kPage, n);
  HAL_FLASH_Lock();
}
}  // namespace
#else
namespace {
vr::Settings cfg{"app"};
uint32_t load() { return cfg.get<uint32_t>("boots").value_or(0); }
void save(uint32_t n) { cfg.set("boots", n); }
}  // namespace
#endif

VR_APP() {
  const uint32_t boots = load();
  vr::log::info("BOOT %u", unsigned(boots));
  save(boots + 1);
  vr::Every tick{1000};
#if APP == 2
  static struct { uint32_t count; uint8_t rest[996]; } record{};
  vr::Every often{20};
#endif
  for (uint32_t s = 0;;) {
    if (tick) vr::log::info("WORK %u", unsigned(++s));
#if APP == 2
    if (often) {
      ++record.count;
      cfg.set("rec", record);
    }
#endif
    vr::delay_ms(1);
  }
}
