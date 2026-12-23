// Is a bus dead when the chip is not set up for it? (STM32, i.MX RT1064, nRF52840) The app reads a BMP280's chip ID over I2C1 and a W25Q32's
// JEDEC ID over SPI1, then breaks one thing at a time in the registers, reads again and repairs it: SCL (then SCK) back
// to an input, the unit's clock enable bit cleared (STM32 also: a GPIO port without its clock, an ADC pin that is not analog,
// the console's TX pin as input), on the i.MX RT also SDA's input select on another pad. On the
// nRF52840 "no-clock" is ENABLE = 0 for I2C and SCK's GPIO direction for SPI. On a chip every broken read fails; "DEAD" is the right answer.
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
#elif defined(STM32F7)
#include <stm32f7xx_hal.h>
#elif defined(STM32C0)
#include <stm32c0xx_hal.h>
#elif defined(NRF52840_XXAA)
#include <nrf.h>
#else
#include <fsl_device_registers.h>
#define IMXRT
#endif

#if defined(NRF52840_XXAA)
vr::I2c i2c{{0, 26, 27}};                    // TWIM0: SDA P0.26, SCL P0.27
vr::I2cDevice baro{i2c, 0x77};
vr::Spi spi{{3, 32 + 15, 32 + 13, 32 + 14}};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kCs = 32 + 12;
// PSEL may change only while the unit is off. The SPIM is off between transfers (the backend turns it on for each).
uint32_t scl_pin(uint32_t pin) {
  uint32_t was = NRF_TWIM0->PSEL.SCL;
  NRF_TWIM0->ENABLE = 0;
  NRF_TWIM0->PSEL.SCL = pin;
  NRF_TWIM0->ENABLE = 6;
  return was;
}
uint32_t sck_pin(uint32_t pin) {
  uint32_t was = NRF_SPIM3->PSEL.SCK;
  NRF_SPIM3->PSEL.SCK = pin;
  return was;
}
#define NO_SCL() scl_pin(0xFFFFFFFF)
#define SCL_BACK(was) scl_pin(was)
#define NO_SCK() sck_pin(0xFFFFFFFF)
#define SCK_BACK(was) sck_pin(was)
#define I2C_CLOCK(on) NRF_TWIM0->ENABLE = (on) ? 6 : 0
#define SPI_CLOCK(on) (on) ? (NRF_P1->DIRSET = 1u << 15) : (NRF_P1->DIRCLR = 1u << 15)   // SCK's GPIO direction
#elif defined(IMXRT)
constexpr vr::PinId kCs = 4;                // GPIO1_IO04
vr::I2c i2c{{1, 17, 16}};                   // LPI2C1 on GPIO_AD_B1_01 and 00
vr::I2cDevice baro{i2c, 0x77};
vr::Spi spi{{1, 64 + 12, 64 + 14, 64 + 15}};   // LPSPI1 on GPIO_SD_B0_00, 02 and 03
#define SCL_PAD IOMUXC->SW_MUX_CTL_PAD[kIOMUXC_SW_MUX_CTL_PAD_GPIO_AD_B1_00]
#define SCK_PAD IOMUXC->SW_MUX_CTL_PAD[kIOMUXC_SW_MUX_CTL_PAD_GPIO_SD_B0_00]
#define SDA_SELECT IOMUXC->SELECT_INPUT[kIOMUXC_LPI2C1_SDA_SELECT_INPUT]
uint32_t to_input(volatile uint32_t& pad) {
  uint32_t was = pad;
  pad = 5;   // ALT5: GPIO
  return was;
}
#define NO_SCL() to_input(SCL_PAD)
#define SCL_BACK(was) SCL_PAD = was
#define NO_SCK() to_input(SCK_PAD)
#define SCK_BACK(was) SCK_PAD = was
#define I2C_CLOCK(on) CCM->CCGR2 = (CCM->CCGR2 & ~CCM_CCGR2_CG3_MASK) | CCM_CCGR2_CG3((on) ? 3 : 0)
#define SPI_CLOCK(on) CCM->CCGR1 = (CCM->CCGR1 & ~CCM_CCGR1_CG0_MASK) | CCM_CCGR1_CG0((on) ? 3 : 0)
#else
constexpr vr::PinId kCs = 4;   // PA4
#if defined(STM32G4) || defined(STM32F1)
constexpr unsigned kScl = 8, kSda = 9;   // G4: I2C1 has no SCL on PB6; F1: the remapped pins, so AFIO_MAPR counts too
#else
constexpr unsigned kScl = 6, kSda = 7;
#endif
vr::I2c i2c{{1, 16 + kSda, 16 + kScl}};
vr::I2cDevice baro{i2c, 0x77};
vr::Spi spi{{1, 5, 7, 6}};   // PA5 SCK, PA7 MOSI, PA6 MISO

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
#define NO_SCL() to_input(GPIOB, kScl)
#define SCL_BACK(was) restore(GPIOB, kScl, was)
#define NO_SCK() to_input(GPIOA, 5)
#define SCK_BACK(was) restore(GPIOA, 5, was)
#define I2C_CLOCK(on) do { if (on) __HAL_RCC_I2C1_CLK_ENABLE(); else __HAL_RCC_I2C1_CLK_DISABLE(); } while (0)
#define STM32_MORE
#if defined(STM32F1) || defined(STM32F4)
constexpr unsigned kTx = 9;    // console: USART1 on PA9
#elif defined(STM32F7)
constexpr unsigned kTx = 8;    // console: USART3 on PD8
#define TX_PORT GPIOD
#else
constexpr unsigned kTx = 2;    // console: USART2 on PA2
#endif
#if !defined(TX_PORT)
#define TX_PORT GPIOA
#endif
#if !defined(STM32F7)             // no ADC model on the F767
vr::AnalogIn pot{0};           // PA0, 1650 mV from the scenario
void adc_check(const char* stage) {
  const unsigned raw = pot.read_raw().value_or(0);
  vr::log::info("ADC %s %s", stage, raw > 2000 && raw < 2096 ? "ok" : "DEAD");
}
#endif
// PB0 as output, driven high; without the port's clock the write is lost.
vr::Pin out{16, vr::Output};
vr::Pwm pwm{17, 1000};         // PB1
void gpio_check(const char* stage, bool clock) {
  GPIOB->BSRR = 1u << 16;
  if (!clock) __HAL_RCC_GPIOB_CLK_DISABLE();
  GPIOB->BSRR = 1u;
  __HAL_RCC_GPIOB_CLK_ENABLE();
  vr::log::info("GPIO %s %s", stage, (GPIOB->ODR & 1u) ? "ok" : "DEAD");
}
#define SPI_CLOCK(on) do { if (on) __HAL_RCC_SPI1_CLK_ENABLE(); else __HAL_RCC_SPI1_CLK_DISABLE(); } while (0)
#endif
vr::SpiDevice flash{spi, kCs, 1000000};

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
  uint32_t was = NO_SCL();
  i2c_check("no-scl");
  SCL_BACK(was);
  i2c_check("scl-back");
  I2C_CLOCK(false);
  i2c_check("no-clock");
  I2C_CLOCK(true);
  i2c_check("clock-back");
#if defined(IMXRT)
  was = SDA_SELECT;
  SDA_SELECT = 0;   // SDA in from GPIO_SD_B1_05
  i2c_check("no-select");
  SDA_SELECT = was;
  i2c_check("select-back");
#endif
  spi_check("start");
  was = NO_SCK();
  spi_check("no-sck");
  SCK_BACK(was);
  spi_check("sck-back");
  SPI_CLOCK(false);
  spi_check("no-clock");
  SPI_CLOCK(true);
  spi_check("clock-back");
#if defined(STM32_MORE)
  gpio_check("start", true);
  gpio_check("no-clock", false);
  gpio_check("clock-back", true);
#if !defined(STM32F7)
  adc_check("start");
#if defined(STM32F1)
  GPIOA->CRL = (GPIOA->CRL & ~0xFu) | 0x4u;
#else
  GPIOA->MODER &= ~3u;
#endif
  adc_check("no-analog");
#if defined(STM32F1)
  GPIOA->CRL &= ~0xFu;
#else
  GPIOA->MODER |= 3u;
#endif
  adc_check("analog-back");
#endif
  vr::log::info("UART start ok");
  vr::delay_ms(10);
  was = to_input(TX_PORT, kTx);
  vr::log::info("UART no-tx ok");
  vr::delay_ms(10);
  restore(TX_PORT, kTx, was);
  vr::log::info("UART tx-back ok");
  pwm.set_duty_permille(250);
  vr::delay_ms(200);
  vr::log::info("PWM start");
  vr::delay_ms(200);
  was = to_input(GPIOB, 1);
  vr::delay_ms(200);
  vr::log::info("PWM no-af");
  vr::delay_ms(200);
  restore(GPIOB, 1, was);
  vr::delay_ms(200);
  vr::log::info("PWM af-back");
  vr::delay_ms(200);
#endif
  vr::log::info("DONE");
  for (;;) vr::delay_ms(1000);
}
