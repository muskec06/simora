// Phase 35/02: what a CubeMX project does without its sensor: HAL's error, then Error_Handler() as CubeMX writes it, for ever and with interrupts off.
#include <stdio.h>
#include <string.h>
#include "stm32f4xx_hal.h"

static UART_HandleTypeDef uart;
static I2C_HandleTypeDef i2c;

void SysTick_Handler(void)
{
    HAL_IncTick();
}

__attribute__((noinline)) void Error_Handler(void)
{
    __disable_irq();
    while (1) {
    }
}

static void say(const char *text)
{
    HAL_UART_Transmit(&uart, (uint8_t *)text, strlen(text), 100);
}

int main(void)
{
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    GPIO_InitTypeDef tx = {.Pin = GPIO_PIN_9, .Mode = GPIO_MODE_AF_PP, .Speed = GPIO_SPEED_FREQ_HIGH, .Alternate = GPIO_AF7_USART1};
    HAL_GPIO_Init(GPIOA, &tx);
    GPIO_InitTypeDef bus = {.Pin = GPIO_PIN_6 | GPIO_PIN_7, .Mode = GPIO_MODE_AF_OD, .Pull = GPIO_PULLUP, .Alternate = GPIO_AF4_I2C1};
    HAL_GPIO_Init(GPIOB, &bus);

    uart.Instance = USART1;
    uart.Init.BaudRate = 115200;
    uart.Init.Mode = UART_MODE_TX_RX;
    HAL_UART_Init(&uart);
    i2c.Instance = I2C1;
    i2c.Init.ClockSpeed = 400000;
    i2c.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    HAL_I2C_Init(&i2c);
    say("imu demo\r\n");

    uint8_t who, raw[2];
    if (HAL_I2C_Mem_Read(&i2c, 0x68 << 1, 0x75, 1, &who, 1, 100) != HAL_OK || who != 0x71)
        Error_Handler();
    for (;;) {
        if (HAL_I2C_Mem_Read(&i2c, 0x68 << 1, 0x3F, 1, raw, 2, 100) != HAL_OK)
            Error_Handler();
        char line[32];
        snprintf(line, sizeof line, "az %d mg\r\n", (int)(int16_t)(raw[0] << 8 | raw[1]) * 1000 / 16384);
        say(line);
        HAL_Delay(200);
    }
}
