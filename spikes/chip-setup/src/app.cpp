// Is a bus dead when the chip is not set up for it? (STM32) The app reads a BMP280's chip ID over I2C1 and a W25Q32's
// JEDEC ID over SPI1, then breaks one thing at a time in the registers, reads again and repairs it: SCL (then SCK) back
// to an input, the unit's clock enable bit cleared. On a chip every broken read fails; "DEAD" is the right answer.
// Prints "<bus> <stage> <ok|DEAD>".
#include <verino.h>
#if defined(STM32F1)
#include <stm32f1xx_hal.h>
#elif defined(STM32F4)
#include <stm32f4xx_hal.h>
#elif defined(STM32G0)
#include <stm32g0xx_hal.h>
#elif defined(STM32G4)
#include <stm32g4xx_hal.h>
#elif defined(STM32L4)
#include <stm32l4xx_hal.h>
#elif defined(STM32C0)
#include <stm32c0xx_hal.h>
#endif

#if defined(STM32G4) || defined(STM32F1)
constexpr unsigned kScl = 8, kSda = 9;   // G4: I2C1 has no SCL on PB6; F1: the remapped pins, so AFIO_MAPR counts too
#else
constexpr unsigned kScl = 6, kSda = 7;
#endif
vr::I2c i2c{{1, 16 + kSda, 16 + kScl}};
vr::I2cDevice baro{i2c, 0x77};
vr::Spi spi{{1, 5, 7, 6}};   // PA5 SCK, PA7 MOSI, PA6 MISO
vr::SpiDevice flash{spi, 4, 1000000};

// Makes a pin an input and gives back what it was.
uint32_t to_input(GPIO_TypeDef* g, unsigned pin) {
#if defined(STM32F1)
  volatile uint32_t& r = pin < 8 ? g->CRL : g->CRH;   // CNF and MODE, 4 bits a pin; 0b0100 = floating input
  uint32_t was = r;
  r = (was & ~(0xFu << (4 * (pin % 8)))) | (0x4u << (4 * (pin % 8)));
#else
  volatile uint32_t& r = g->MODER;
  uint32_t was = r;
  r = was & ~(3u << (2 * pin));
#endif
  return was;
}
void restore(GPIO_TypeDef* g, unsigned pin, uint32_t was) {
#if defined(STM32F1)
  (pin < 8 ? g->CRL : g->CRH) = was;
#else
  (void)pin;
  g->MODER = was;
#endif
}

void i2c_check(const char* stage) {
  uint8_t id = 0;
  bool ok = baro.read_reg(0xD0, &id, 1) == vr::Err::Ok && id == 0x58;
  vr::log::info("I2C %s %s", stage, ok ? "ok" : "DEAD");
}
void spi_check(const char* stage) {
  const uint8_t cmd = 0x9F;
  uint8_t id[3] = {};
  bool ok = flash.write_read(&cmd, 1, id, 3) == vr::Err::Ok && id[0] == 0xEF && id[1] == 0x40 && id[2] == 0x16;
  vr::log::info("SPI %s %s", stage, ok ? "ok" : "DEAD");
}

VR_APP() {
  vr::delay_ms(20);
  i2c_check("start");
  uint32_t was = to_input(GPIOB, kScl);
  i2c_check("no-scl");
  restore(GPIOB, kScl, was);
  i2c_check("scl-back");
  __HAL_RCC_I2C1_CLK_DISABLE();
  i2c_check("no-clock");
  __HAL_RCC_I2C1_CLK_ENABLE();
  i2c_check("clock-back");
  spi_check("start");
  was = to_input(GPIOA, 5);
  spi_check("no-sck");
  restore(GPIOA, 5, was);
  spi_check("sck-back");
  __HAL_RCC_SPI1_CLK_DISABLE();
  spi_check("no-clock");
  __HAL_RCC_SPI1_CLK_ENABLE();
  spi_check("clock-back");
  vr::log::info("DONE");
  for (;;) vr::delay_ms(1000);
}
