/* An STM32Cube app without Verino and with no word about its clock to Simora: it sets the clock as CubeMX writes it (or leaves the reset clock,
 * RESET_CLOCK), derives the timers from what the HAL says, and reports by its own SysTick. TIM3 CH1 (PA6, APB1) gives 1 kHz, TIM1 CH1 (PA8, APB2)
 * 2 kHz. After three ticks it resets itself once: the clock tree starts again, and the reset flags tell which start this is. */
#include <stdio.h>
#include <string.h>
#if defined(STM32F1)
#include "stm32f1xx_hal.h"
#elif defined(STM32F4)
#include "stm32f4xx_hal.h"
#elif defined(STM32F7)
#include "stm32f7xx_hal.h"
#elif defined(STM32L4)
#include "stm32l4xx_hal.h"
#elif defined(STM32G0)
#include "stm32g0xx_hal.h"
#elif defined(STM32G4)
#include "stm32g4xx_hal.h"
#elif defined(STM32C0)
#include "stm32c0xx_hal.h"
#else
#include "stm32h7xx_hal.h"
#endif

#if defined(STM32F1) || defined(STM32F4)
#define UART USART1
#define UART_PORT GPIOA
#define UART_PIN GPIO_PIN_9
#define UART_AF 7
#define UART_ON() __HAL_RCC_USART1_CLK_ENABLE()
#elif defined(STM32F7) || defined(STM32H7)
#define UART USART3
#define UART_PORT GPIOD
#define UART_PIN GPIO_PIN_8
#define UART_AF 7
#define UART_ON() __HAL_RCC_USART3_CLK_ENABLE()
#else
#define UART USART2
#define UART_PORT GPIOA
#define UART_PIN GPIO_PIN_2
#if defined(STM32G0) || defined(STM32C0)
#define UART_AF 1
#else
#define UART_AF 7
#endif
#define UART_ON() __HAL_RCC_USART2_CLK_ENABLE()
#endif

#if defined(STM32G0) || defined(STM32C0)
#define TIM3_AF 1
#define TIM1_AF 2
#elif defined(STM32G4)
#define TIM3_AF 2
#define TIM1_AF 6
#else
#define TIM3_AF 2
#define TIM1_AF 1
#endif

static UART_HandleTypeDef uart;

void SysTick_Handler(void) { HAL_IncTick(); }

static void say(const char *text) { HAL_UART_Transmit(&uart, (const uint8_t *)text, (uint16_t)strlen(text), 100); }

static void stop(void) {
    for (;;) {
    }
}

static void clocks(void) {
#ifndef RESET_CLOCK
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};
    uint32_t wait;
    clk.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_PCLK1;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
#ifndef STM32C0
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
#endif
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
#if !defined(STM32G0) && !defined(STM32C0)
    clk.ClockType |= RCC_CLOCKTYPE_PCLK2;
    clk.APB2CLKDivider = RCC_HCLK_DIV1;
#endif
#if defined(STM32F1) /* crystal 8 MHz x 9 = 72 MHz */
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_ON;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLMUL = RCC_PLL_MUL9;
    clk.APB1CLKDivider = RCC_HCLK_DIV2;
    wait = FLASH_LATENCY_2;
#elif defined(STM32F4) /* crystal 25 MHz / 25 x 200 / 2 = 100 MHz */
    __HAL_RCC_PWR_CLK_ENABLE();
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_ON;
    osc.PLL = (RCC_PLLInitTypeDef){RCC_PLL_ON, RCC_PLLSOURCE_HSE, 25, 200, RCC_PLLP_DIV2, 4};
    clk.APB1CLKDivider = RCC_HCLK_DIV2;
    wait = FLASH_LATENCY_3;
#elif defined(STM32F7) /* clock input 8 MHz / 4 x 216 / 2 = 216 MHz */
    __HAL_RCC_PWR_CLK_ENABLE();
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_BYPASS;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM = 4;
    osc.PLL.PLLN = 216;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLQ = 9;
    osc.PLL.PLLR = 2;
    clk.APB1CLKDivider = RCC_HCLK_DIV4;
    clk.APB2CLKDivider = RCC_HCLK_DIV2;
    wait = FLASH_LATENCY_7;
#elif defined(STM32L4) /* MSI 4 MHz x 40 / 2 = 80 MHz */
    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);
    osc.OscillatorType = RCC_OSCILLATORTYPE_MSI;
    osc.MSIState = RCC_MSI_ON;
    osc.MSIClockRange = RCC_MSIRANGE_6;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_MSI;
    osc.PLL.PLLM = 1;
    osc.PLL.PLLN = 40;
    osc.PLL.PLLP = RCC_PLLP_DIV7;
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    wait = FLASH_LATENCY_4;
#elif defined(STM32G0) /* HSI 16 MHz x 8 / 2 = 64 MHz */
    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1);
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    osc.HSIState = RCC_HSI_ON;
    osc.HSIDiv = RCC_HSI_DIV1;
    osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSI;
    osc.PLL.PLLM = RCC_PLLM_DIV1;
    osc.PLL.PLLN = 8;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    wait = FLASH_LATENCY_2;
#elif defined(STM32G4) /* crystal 24 MHz / 6 x 85 / 2 = 170 MHz */
    HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST);
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_ON;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM = RCC_PLLM_DIV6;
    osc.PLL.PLLN = 85;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    clk.APB1CLKDivider = RCC_HCLK_DIV4;
    wait = FLASH_LATENCY_4;
#elif defined(STM32C0) /* HSI 48 MHz, undivided */
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    osc.HSIState = RCC_HSI_ON;
    osc.HSIDiv = RCC_HSI_DIV1;
    osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
    clk.SYSCLKDivider = RCC_SYSCLK_DIV1;
    clk.AHBCLKDivider = RCC_HCLK_DIV1;
    clk.APB1CLKDivider = RCC_APB1_DIV1;
    wait = FLASH_LATENCY_1;
#else /* H7: clock input 8 MHz / 4 x 400 / 2 = 400 MHz, AHB 200 MHz, APBs 100 MHz */
    HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_BYPASS;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM = 4;
    osc.PLL.PLLN = 400;
    osc.PLL.PLLP = 2;
    osc.PLL.PLLQ = 8;
    osc.PLL.PLLR = 2;
    osc.PLL.PLLRGE = RCC_PLL1VCIRANGE_1;
    osc.PLL.PLLVCOSEL = RCC_PLL1VCOWIDE;
    clk.ClockType |= RCC_CLOCKTYPE_D1PCLK1 | RCC_CLOCKTYPE_D3PCLK1;
    clk.SYSCLKDivider = RCC_SYSCLK_DIV1;
    clk.AHBCLKDivider = RCC_HCLK_DIV2;
    clk.APB3CLKDivider = RCC_APB3_DIV2;
    clk.APB1CLKDivider = RCC_APB1_DIV2;
    clk.APB2CLKDivider = RCC_APB2_DIV2;
    clk.APB4CLKDivider = RCC_APB4_DIV2;
    wait = FLASH_LATENCY_4;
#endif
    if (HAL_RCC_OscConfig(&osc) != HAL_OK || HAL_RCC_ClockConfig(&clk, wait) != HAL_OK)
        stop();
#endif
}

static void pin(GPIO_TypeDef *port, uint32_t which, uint32_t af) {
    GPIO_InitTypeDef io = {0};
    io.Pin = which;
    io.Mode = GPIO_MODE_AF_PP;
    io.Speed = GPIO_SPEED_FREQ_HIGH;
#ifndef STM32F1
    io.Alternate = af;
#else
    (void)af;
#endif
    HAL_GPIO_Init(port, &io);
}

/* A timer's clock: its APB, twice that when the APB is divided (every family's clock chapter). */
static uint32_t timer_hz(uint32_t pclk) {
    return pclk == HAL_RCC_GetHCLKFreq() ? pclk : 2 * pclk;
}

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
