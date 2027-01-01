// Simora phase 44/01. The console UART at 9600 baud, 10 bits a byte: 96 bytes take 100 ms to the end of the last stop bit (TC); the data register is free (TXE)
// two bytes earlier, as one waits in it and one is on the line: the time at which code that looks at TXE drops the driver pin of an RS-485 line.
// Then it takes lines: ReceiveToIdle with interrupts hears every byte and the pause after them. BROKEN reads them one by one and does something else for 5 ms
// after each, while a byte takes 1.04 ms: it is overrun, as on a chip.
#include <stdio.h>
#include <string.h>

#if defined(STM32F4)
#include "stm32f4xx_hal.h"
#define UART USART1
#define UART_IRQ USART1_IRQn
#define UART_HANDLER USART1_IRQHandler
#elif defined(STM32F1)
#include "stm32f1xx_hal.h"
#define UART USART1
#define UART_IRQ USART1_IRQn
#define UART_HANDLER USART1_IRQHandler
#elif defined(STM32G0)
#include "stm32g0xx_hal.h"
#define UART USART2
#define UART_IRQ USART2_IRQn
#define UART_HANDLER USART2_IRQHandler
#else
#include "stm32l4xx_hal.h"
#define UART USART2
#define UART_IRQ USART2_IRQn
#define UART_HANDLER USART2_IRQHandler
#endif

static UART_HandleTypeDef port;
static uint8_t line[64];
static volatile uint16_t got;

void SysTick_Handler(void) { HAL_IncTick(); }
void UART_HANDLER(void) { HAL_UART_IRQHandler(&port); }
void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *h, uint16_t n) { (void)h; got = n; }

void HAL_UART_MspInit(UART_HandleTypeDef *h) {
  (void)h;
  GPIO_InitTypeDef io = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  io.Mode = GPIO_MODE_AF_PP;
  io.Speed = GPIO_SPEED_FREQ_HIGH;
#if defined(STM32F1)
  __HAL_RCC_USART1_CLK_ENABLE();
  io.Pin = GPIO_PIN_9;
  HAL_GPIO_Init(GPIOA, &io);
  io.Pin = GPIO_PIN_10;
  io.Mode = GPIO_MODE_INPUT;
  io.Pull = GPIO_PULLUP;
#elif defined(STM32F4)
  __HAL_RCC_USART1_CLK_ENABLE();
  io.Pin = GPIO_PIN_9 | GPIO_PIN_10;
  io.Alternate = GPIO_AF7_USART1;
#else
  __HAL_RCC_USART2_CLK_ENABLE();
  io.Pin = GPIO_PIN_2 | GPIO_PIN_3;
#if defined(STM32G0)
  io.Alternate = GPIO_AF1_USART2;
#else
  io.Alternate = GPIO_AF7_USART2;
#endif
#endif
  HAL_GPIO_Init(GPIOA, &io);
}

static void say(const char *s) { HAL_UART_Transmit(&port, (const uint8_t *)s, strlen(s), 1000); }

int main(void) {
  HAL_Init();
  port.Instance = UART;
  port.Init.BaudRate = 9600;
  port.Init.WordLength = UART_WORDLENGTH_8B;
  port.Init.StopBits = UART_STOPBITS_1;
  port.Init.Parity = UART_PARITY_NONE;
  port.Init.Mode = UART_MODE_TX_RX;
  port.Init.OverSampling = UART_OVERSAMPLING_16;
  HAL_UART_Init(&port);
  char text[96];
  uint32_t t0 = HAL_GetTick();
  for (int i = 0; i < 96; ++i) {
    while (!__HAL_UART_GET_FLAG(&port, UART_FLAG_TXE)) {}
#if defined(STM32F4) || defined(STM32F1)
    UART->DR = i < 95 ? '-' : '\n';
#else
    UART->TDR = i < 95 ? '-' : '\n';
#endif
  }
  while (!__HAL_UART_GET_FLAG(&port, UART_FLAG_TXE)) {}
  const uint32_t room = HAL_GetTick() - t0;
  while (!__HAL_UART_GET_FLAG(&port, UART_FLAG_TC)) {}
  const uint32_t done = HAL_GetTick() - t0;
  snprintf(text, sizeof text, "96 bytes: room after %lu ms, on the line for %lu ms\n", (unsigned long)room, (unsigned long)done);
  say(text);
#ifdef BROKEN
  for (;;) {
    unsigned n = 0;
    while (n < sizeof line - 1 && HAL_UART_Receive(&port, &line[n], 1, n ? 20 : HAL_MAX_DELAY) == HAL_OK) {
      ++n;
      HAL_Delay(5);
    }
    line[n] = 0;
    snprintf(text, sizeof text, "heard %u: %.40s\n", n, (char *)line);
    say(text);
  }
#else
  HAL_NVIC_SetPriority(UART_IRQ, 5, 0);
  HAL_NVIC_EnableIRQ(UART_IRQ);
  for (;;) {
    got = 0;
    HAL_UARTEx_ReceiveToIdle_IT(&port, line, sizeof line - 1);
    while (!got) __WFI();
    line[got] = 0;
    snprintf(text, sizeof text, "heard %u: %.40s\n", (unsigned)got, (char *)line);
    say(text);
  }
#endif
}
