// Is a bus dead when the chip is not set up for it? (STM32, i.MX RT1064, nRF52840, ESP32) The app reads a BMP280's chip ID over I2C1 and a W25Q32's
// JEDEC ID over SPI1, then breaks one thing at a time in the registers, reads again and repairs it: SCL (then SCK) back
// to an input, the unit's clock enable bit cleared (STM32 also: a GPIO port without its clock, an ADC pin that is not analog,
// the console's TX pin as input), on the i.MX RT also SDA's input select on another pad. On the
// nRF52840 "no-clock" is ENABLE = 0 for I2C and SCK's GPIO direction for SPI. On a chip every broken read fails; "DEAD" is the right answer.
// On the ESP32, S3 and C3 a pin leaves its unit in the GPIO matrix and IO_MUX (SCL, SCK, MOSI) or SDA comes in from another pin; the
// ESP32 also drives the input-only GPIO34 and uses SPI2's own chip select.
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
#elif defined(STM32H7)
#include <stm32h7xx_hal.h>
#elif defined(STM32C0)
#include <stm32c0xx_hal.h>
#elif defined(ESP_PLATFORM)
#include <driver/spi_master.h>
#include <soc/gpio_periph.h>
#include <soc/gpio_reg.h>
#include <soc/gpio_sig_map.h>
#include <soc/io_mux_reg.h>
#elif defined(NRF52840_XXAA)
#include <nrf.h>
#else
#include <fsl_device_registers.h>
#define IMXRT
#endif

#if defined(ESP_PLATFORM)
#if defined(CONFIG_IDF_TARGET_ESP32)
constexpr vr::PinId kSda = 21, kScl = 22, kCs = 4, kSck = 18, kMiso = 19, kMosi = 23;   // SPI3 on its IO_MUX pins
vr::Spi spi{{3, kSck, kMosi, kMiso}};
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::PinId kSda = 8, kScl = 9, kCs = 10, kSck = 5, kMiso = 6, kMosi = 7;       // SPI2 through the matrix
vr::Spi spi{{2, kSck, kMosi, kMiso}};
#else
constexpr vr::PinId kSda = 5, kScl = 4, kCs = 10, kSck = 6, kMiso = 2, kMosi = 7;       // C3: SPI2 on its IO_MUX pins
vr::Spi spi{{2, kSck, kMosi, kMiso}};
#endif
vr::I2c i2c{{0, kSda, kScl}};
vr::I2cDevice baro{i2c, 0x77};
// Takes a pin off its unit, as a second driver that claims the pin does: the matrix output becomes the plain GPIO and the
// IO_MUX function the GPIO one. Two registers, so both come back.
struct PadWas { uint32_t matrix, mux; };
PadWas off_unit(unsigned pin) {
  PadWas was{REG_READ(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * pin), REG_READ(GPIO_PIN_MUX_REG[pin])};
  REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * pin, SIG_GPIO_OUT_IDX);
  PIN_FUNC_SELECT(GPIO_PIN_MUX_REG[pin], PIN_FUNC_GPIO);
  return was;
}
void on_unit(unsigned pin, PadWas was) {
  REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * pin, was.matrix);
  REG_WRITE(GPIO_PIN_MUX_REG[pin], was.mux);
}
#elif defined(NRF52840_XXAA)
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
#elif defined(STM32F7) || defined(STM32H7)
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

#if defined(ESP_PLATFORM)
#if defined(CONFIG_IDF_TARGET_ESP32)
// GPIO34 has no output driver: enabling and setting it does nothing. (The driver refuses it; registers do not.)
void input_only_check() {
  REG_WRITE(GPIO_ENABLE1_W1TS_REG, 1u << 2);
  REG_WRITE(GPIO_OUT1_W1TS_REG, 1u << 2);
  vr::log::info("GPIO input-only %s", (REG_READ(GPIO_IN1_REG) & (1u << 2)) ? "ok" : "DEAD");
}
// SPI2's own chip select 0 through the matrix (GPIO27, not its IO_MUX pin GPIO15).
void hspi_check() {
  spi_bus_config_t bus = {};
  bus.sclk_io_num = 25; bus.mosi_io_num = 26; bus.miso_io_num = 33; bus.quadwp_io_num = -1; bus.quadhd_io_num = -1;
  spi_device_interface_config_t dev = {};
  dev.clock_speed_hz = 1000000; dev.spics_io_num = 27; dev.queue_size = 1;
  spi_device_handle_t h;
  spi_transaction_t t = {};
  t.flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_USE_RXDATA;
  t.length = 32; t.tx_data[0] = 0x9F;
  bool ok = spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO) == ESP_OK && spi_bus_add_device(SPI2_HOST, &dev, &h) == ESP_OK &&
            spi_device_polling_transmit(h, &t) == ESP_OK && t.rx_data[1] == 0xEF && t.rx_data[2] == 0x40;
  vr::log::info("SPI2 hw-cs %s", ok ? "ok" : "DEAD");
}
#endif

VR_APP() {
  vr::delay_ms(20);
  i2c_check("start");
  PadWas was = off_unit(kScl);
  i2c_check("no-scl");
  on_unit(kScl, was);
  i2c_check("scl-back");
  uint32_t in = REG_READ(GPIO_FUNC0_IN_SEL_CFG_REG + 4 * I2CEXT0_SDA_IN_IDX);
  REG_WRITE(GPIO_FUNC0_IN_SEL_CFG_REG + 4 * I2CEXT0_SDA_IN_IDX, 0x80 | kCs);   // SDA in from another pin
  i2c_check("no-select");
  REG_WRITE(GPIO_FUNC0_IN_SEL_CFG_REG + 4 * I2CEXT0_SDA_IN_IDX, in);
  i2c_check("select-back");
  REG_CLR_BIT(GPIO_PIN_MUX_REG[kSda], FUN_PU);   // no pull-ups in the chip: fine on a board with resistors, which the
  REG_CLR_BIT(GPIO_PIN_MUX_REG[kScl], FUN_PU);   // simulator assumes (docs/limits.md)
  i2c_check("no-pullup");
  spi_check("start");
  was = off_unit(kSck);
  spi_check("no-sck");
  on_unit(kSck, was);
  spi_check("sck-back");
  was = off_unit(kMosi);
  spi_check("no-mosi");
  on_unit(kMosi, was);
  spi_check("mosi-back");
#if defined(CONFIG_IDF_TARGET_ESP32)
  input_only_check();
  hspi_check();
#endif
  vr::log::info("DONE");
  for (;;) vr::delay_ms(1000);
}
#else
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
#endif
