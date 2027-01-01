// Simora phase 25/01 firmware: commands typed on the console, and a number kept in flash. `keep 21` keeps 21 and says its double; the next
// start says what was kept. ESP32-S3 and C6 keep it in a partition above 8 MB of a 16 MB flash, the STM32 in vr::Settings.
#include <verino.h>
#include <verino_settings.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>

#ifdef ESP_PLATFORM
#include "esp_partition.h"
namespace {
const esp_partition_t* high() { return esp_partition_find_first(ESP_PARTITION_TYPE_DATA, esp_partition_subtype_t(0x40), "high"); }
uint32_t kept() {
  uint32_t n = 0;
  esp_partition_read(high(), 0xFF000, &n, sizeof n);
  return n;
}
bool keep(uint32_t n) {
  return esp_partition_erase_range(high(), 0xFF000, 4096) == ESP_OK && esp_partition_write(high(), 0xFF000, &n, sizeof n) == ESP_OK;
}
void listen() {}
int typed() {
  const int c = getchar();
  if (c == EOF) clearerr(stdin);
  return c;
}
}  // namespace
#else
#include "stm32g0xx_hal.h"
namespace {
vr::Settings cfg{"app"};
uint32_t kept() { return cfg.get<uint32_t>("n").value_or(0xFFFFFFFF); }
bool keep(uint32_t n) { return cfg.set("n", n) == vr::Err::Ok; }
void listen() {   // Verino's console only transmits: its receiver at PA3
  GPIO_InitTypeDef pin = {};
  pin.Pin = GPIO_PIN_3;
  pin.Mode = GPIO_MODE_AF_PP;
  pin.Pull = GPIO_PULLUP;
  pin.Alternate = GPIO_AF1_USART2;
  HAL_GPIO_Init(GPIOA, &pin);
  while (!(USART2->ISR & USART_ISR_TC)) {}
  USART2->CR1 &= ~USART_CR1_UE;   // the FIFO of 8 bytes can be turned on only then
  USART2->CR1 |= USART_CR1_RE | USART_CR1_FIFOEN;
  USART2->CR1 |= USART_CR1_UE;
}
int typed() { return USART2->ISR & USART_ISR_RXNE_RXFNE ? int(USART2->RDR & 0xFF) : EOF; }
}  // namespace
#endif

VR_APP() {
  const uint32_t n = kept();
  if (n == 0xFFFFFFFF) vr::log::info("KEPT nothing");
  else vr::log::info("KEPT %u", unsigned(n));
  listen();   // after the first line: that starts the console
  char line[32];
  for (size_t at = 0;;) {
    const int c = typed();
    if (c == EOF) {
      vr::delay_ms(1);
    } else if (c != '\n' && c != '\r') {
      if (at + 1 < sizeof line) line[at++] = char(c);
    } else if (at) {
      line[at] = 0;
      at = 0;
      const unsigned long value = strtoul(line + 5, nullptr, 10);
      if (strncmp(line, "keep ", 5) != 0) vr::log::warn("what is %s?", line);
      else if (!keep(value)) vr::log::error("NOT KEPT");
      else vr::log::info("KEEP %lu, twice %lu", value, 2 * value);
    }
  }
}
