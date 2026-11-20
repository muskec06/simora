// Stand-in for CubeMX's main.c: the clock after reset (G0: HSI 16 MHz, L1: MSI 2.097 MHz), USART2 at
// 115200 as the console, the LED as an output and the button as an EXTI input on its falling edge.
// Verino then owns the EXTI line (VR_IOC_EXTI_MASK) and the HAL callbacks.
#include "verino_ioc.h"
void vr_app_main(void);
extern UART_HandleTypeDef huart2;

#if defined(STM32G0xx)
#define LED_PORT GPIOA
#define LED_PIN GPIO_PIN_5
#define BTN_PORT GPIOC
#define BTN_PIN GPIO_PIN_13
#define BTN_IRQ EXTI4_15_IRQn
#define USART2_AF GPIO_AF1_USART2
void EXTI4_15_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(BTN_PIN); }
#else
#define LED_PORT GPIOB
#define LED_PIN GPIO_PIN_7
#define BTN_PORT GPIOA
#define BTN_PIN GPIO_PIN_0
#define BTN_IRQ EXTI0_IRQn
#define USART2_AF GPIO_AF7_USART2
void EXTI0_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(BTN_PIN); }
#endif

void SysTick_Handler(void) { HAL_IncTick(); }
void USART2_IRQHandler(void) { HAL_UART_IRQHandler(&huart2); }

void HAL_UART_MspInit(UART_HandleTypeDef* h) {
  if (h->Instance != USART2) return;
  __HAL_RCC_USART2_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  GPIO_InitTypeDef g = {0};
  g.Pin = GPIO_PIN_2 | GPIO_PIN_3;
  g.Mode = GPIO_MODE_AF_PP;
  g.Pull = GPIO_PULLUP;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Alternate = USART2_AF;
  HAL_GPIO_Init(GPIOA, &g);
}

static void MX_USART2_UART_Init(void) {
  huart2.Instance = USART2;
  huart2.Init.BaudRate = 115200;
  huart2.Init.WordLength = UART_WORDLENGTH_8B;
  huart2.Init.StopBits = UART_STOPBITS_1;
  huart2.Init.Parity = UART_PARITY_NONE;
  huart2.Init.Mode = UART_MODE_TX_RX;
  huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart2.Init.OverSampling = UART_OVERSAMPLING_16;
  HAL_UART_Init(&huart2);
}

static void MX_GPIO_Init(void) {
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  GPIO_InitTypeDef g = {0};
  g.Pin = LED_PIN;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LED_PORT, &g);
  g.Pin = BTN_PIN;
  g.Mode = GPIO_MODE_IT_FALLING;
  g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(BTN_PORT, &g);
  HAL_NVIC_SetPriority(BTN_IRQ, 2, 0);
  HAL_NVIC_EnableIRQ(BTN_IRQ);
}

int main(void) {
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();
  vr_app_main();
}
