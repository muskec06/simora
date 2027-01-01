// A CDC port with TinyUSB: a line every 500 ms while a terminal is there, and each line that comes back with "heard". The LED toggles with every line.
#include <stdio.h>
#include <string.h>
#include "tusb.h"
#ifdef STM32F4
#include "stm32f4xx_hal.h"
#else
#include "stm32f1xx_hal.h"
#endif

#define CDC_IN 0x82
#define CDC_OUT 0x02
#define CDC_NOTIFY 0x81

static const tusb_desc_device_t device = {
    .bLength = sizeof(tusb_desc_device_t), .bDescriptorType = TUSB_DESC_DEVICE, .bcdUSB = 0x0200, .bDeviceClass = TUSB_CLASS_MISC, .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD, .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE, .idVendor = 0xCAFE, .idProduct = 0x4001, .bcdDevice = 0x0100, .bNumConfigurations = 1};
static const uint8_t config[] = {TUD_CONFIG_DESCRIPTOR(1, 2, 0, TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN, 0, 100), TUD_CDC_DESCRIPTOR(0, 0, CDC_NOTIFY, 8, CDC_OUT, CDC_IN, 64)};

const uint8_t *tud_descriptor_device_cb(void) { return (const uint8_t *)&device; }
const uint8_t *tud_descriptor_configuration_cb(uint8_t index) { (void)index; return config; }
const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t language) { (void)index; (void)language; return NULL; }

void SysTick_Handler(void) { HAL_IncTick(); }
#ifdef STM32F4
void OTG_FS_IRQHandler(void) { tud_int_handler(0); }
#else
void USB_HP_CAN1_TX_IRQHandler(void) { tud_int_handler(0); }
void USB_LP_CAN1_RX0_IRQHandler(void) { tud_int_handler(0); }
void USBWakeUp_IRQHandler(void) { tud_int_handler(0); }
#endif
uint32_t tusb_time_millis_api(void) { return HAL_GetTick(); }

static void clocks(void) {
  RCC_OscInitTypeDef osc = {.OscillatorType = RCC_OSCILLATORTYPE_HSE, .HSEState = RCC_HSE_ON, .PLL = {.PLLState = RCC_PLL_ON, .PLLSource = RCC_PLLSOURCE_HSE}};
  RCC_ClkInitTypeDef bus = {.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2, .SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK,
                            .AHBCLKDivider = RCC_SYSCLK_DIV1, .APB1CLKDivider = RCC_HCLK_DIV2, .APB2CLKDivider = RCC_HCLK_DIV1};
#ifdef STM32F4
  osc.PLL.PLLM = 25;   // 25 MHz crystal: 96 MHz, and 48 MHz on Q
  osc.PLL.PLLN = 192;
  osc.PLL.PLLP = RCC_PLLP_DIV2;
  osc.PLL.PLLQ = 4;
  HAL_RCC_OscConfig(&osc);
  HAL_RCC_ClockConfig(&bus, FLASH_LATENCY_3);
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  GPIO_InitTypeDef pins = {.Pin = GPIO_PIN_11 | GPIO_PIN_12, .Mode = GPIO_MODE_AF_PP, .Speed = GPIO_SPEED_FREQ_VERY_HIGH, .Alternate = GPIO_AF10_OTG_FS};
  HAL_GPIO_Init(GPIOA, &pins);
  __HAL_RCC_USB_OTG_FS_CLK_ENABLE();
  USB_OTG_FS->GCCFG |= USB_OTG_GCCFG_NOVBUSSENS;
#else
  osc.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
  osc.PLL.PLLMUL = RCC_PLL_MUL9;   // 8 MHz crystal: 72 MHz, USB has it divided by 1.5
  HAL_RCC_OscConfig(&osc);
  HAL_RCC_ClockConfig(&bus, FLASH_LATENCY_2);
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_USB_CLK_ENABLE();
#endif
  GPIO_InitTypeDef led = {.Pin = GPIO_PIN_13, .Mode = GPIO_MODE_OUTPUT_PP, .Speed = GPIO_SPEED_FREQ_LOW};
  HAL_GPIO_Init(GPIOC, &led);
}

static void say(const char *text) {
  while (*text) {   // as much as there is room for, and the stack goes on in between
    text += tud_cdc_write(text, strlen(text));
    tud_cdc_write_flush();
    tud_task();
  }
}

int main(void) {
  HAL_Init();
  clocks();
  const tusb_rhport_init_t as_device = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
  tusb_init(0, &as_device);
  uint32_t next = 0, beat = 0;
  char line[200], out[230];
  size_t n = 0;
  for (;;) {
    tud_task();
    while (tud_cdc_available()) {
      const char c = (char)tud_cdc_read_char();
      if (c != '\n' && n < sizeof line - 1) {
        line[n++] = c;
        continue;
      }
      line[n] = 0;
      n = 0;
      snprintf(out, sizeof out, "heard '%s'\n", line);
      say(out);
    }
    if (tud_cdc_connected() && HAL_GetTick() >= next) {
      next = HAL_GetTick() + 500;
      HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
      snprintf(out, sizeof out, "BEAT %u\n", (unsigned)beat++);
      say(out);
    }
  }
}
