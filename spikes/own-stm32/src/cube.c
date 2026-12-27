/* An STM32Cube app without Verino and with no word about its clock to Simora: it sets the clock as CubeMX writes it (or leaves the reset clock,
 * RESET_CLOCK), derives the timers from what the HAL says, and reports by its own SysTick. TIM3 CH1 (PA6, APB1) gives 1 kHz, TIM1 CH1 (PA8, APB2)
 * 2 kHz. After three ticks it resets itself once: the clock tree starts again, and the reset flags tell which start this is. */
#include <stdio.h>
#include <string.h>
#include "family.h"

static UART_HandleTypeDef uart;

void SysTick_Handler(void) { HAL_IncTick(); }

static void say(const char *text) { HAL_UART_Transmit(&uart, (const uint8_t *)text, (uint16_t)strlen(text), 100); }

static void square(TIM_TypeDef *unit, uint32_t clock, uint32_t hz) {
    TIM_HandleTypeDef t = {0};
    TIM_OC_InitTypeDef oc = {0};
    t.Instance = unit;
    t.Init.Prescaler = clock / 1000000 - 1; /* a count per microsecond: every clock used here is a whole number of MHz */
    t.Init.Period = 1000000 / hz - 1;
    t.Init.CounterMode = TIM_COUNTERMODE_UP;
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 1000000 / hz / 4;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    if (HAL_TIM_PWM_Init(&t) != HAL_OK || HAL_TIM_PWM_ConfigChannel(&t, &oc, TIM_CHANNEL_1) != HAL_OK ||
        HAL_TIM_PWM_Start(&t, TIM_CHANNEL_1) != HAL_OK)
        stop();
}

int main(void) {
    HAL_Init();
#if defined(STM32L4) || defined(STM32G0) || defined(STM32G4)
    __HAL_RCC_PWR_CLK_ENABLE(); /* in CubeMX's HAL_MspInit */
#endif
    clocks();
    __HAL_RCC_GPIOA_CLK_ENABLE();
#if defined(STM32F7) || defined(STM32H7)
    __HAL_RCC_GPIOD_CLK_ENABLE();
#endif
    UART_ON();
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    pin(UART_PORT, UART_PIN, UART_AF);
    pin(GPIOA, GPIO_PIN_6, TIM3_AF);
    pin(GPIOA, GPIO_PIN_8, TIM1_AF);
    uart.Instance = UART;
    uart.Init.BaudRate = 115200;
    uart.Init.WordLength = UART_WORDLENGTH_8B;
    uart.Init.StopBits = UART_STOPBITS_1;
    uart.Init.Parity = UART_PARITY_NONE;
    uart.Init.Mode = UART_MODE_TX;
    if (HAL_UART_Init(&uart) != HAL_OK)
        stop();
    int again = __HAL_RCC_GET_FLAG(RCC_FLAG_SFTRST) != 0;
    __HAL_RCC_CLEAR_RESET_FLAGS();
    char line[32];
    snprintf(line, sizeof line, "START %d LEFT %d\r\n", again ? 2 : 1, __HAL_RCC_GET_FLAG(RCC_FLAG_PINRST) != 0);
    say(line);
    square(TIM3, timer_hz(HAL_RCC_GetPCLK1Freq()), 1000);
#if defined(STM32G0) || defined(STM32C0)
    square(TIM1, timer_hz(HAL_RCC_GetPCLK1Freq()), 2000);
#else
    square(TIM1, timer_hz(HAL_RCC_GetPCLK2Freq()), 2000);
#endif
    for (unsigned n = 1;; n++) {
        HAL_Delay(500);
        snprintf(line, sizeof line, "TICK %u\r\n", n);
        say(line);
        if (n == 3 && !again)
            NVIC_SystemReset();
    }
}
