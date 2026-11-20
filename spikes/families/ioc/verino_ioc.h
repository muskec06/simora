// Stand-in for the tools/ioc.py output: USART2 is the console, the button's EXTI line is Verino's.
#pragma once
#include "main.h"
#define VR_IOC_I2C_MAX 1
#define VR_IOC_SPI_MAX 1
#define VR_IOC_UART_MAX 3
#define VR_IOC_UART_RX_MASK 0x0u
#if defined(STM32G0xx)
#define VR_IOC_EXTI_MASK 0x2000u   // PC13 (B1)
#else
#define VR_IOC_EXTI_MASK 0x0001u   // PA0 (user button)
#endif
#define VR_IOC_ADC_MAX 1
#define VR_IOC_ADC_FREE_MASK 0x0u
#define VR_IOC_TIM_MAX 1
#ifdef __cplusplus
extern "C" {
#endif
extern I2C_HandleTypeDef* const vr_ioc_i2c[VR_IOC_I2C_MAX];
extern SPI_HandleTypeDef* const vr_ioc_spi[VR_IOC_SPI_MAX];
extern UART_HandleTypeDef* const vr_ioc_uart[VR_IOC_UART_MAX];
extern UART_HandleTypeDef* const vr_ioc_log_uart;
typedef struct { unsigned char pin, adc, channel; } VrIocAdcPin;
extern ADC_HandleTypeDef* const vr_ioc_adc[VR_IOC_ADC_MAX];
extern const VrIocAdcPin vr_ioc_adc_pins[];
extern const unsigned vr_ioc_adc_pin_count;
typedef struct { unsigned char pin, tim, channel, mode; } VrIocTimPin;
#if defined(HAL_TIM_MODULE_ENABLED)
extern TIM_HandleTypeDef* const vr_ioc_tim[VR_IOC_TIM_MAX];
#endif
extern const unsigned long vr_ioc_tim_clock[VR_IOC_TIM_MAX];
extern const VrIocTimPin vr_ioc_tim_pins[];
extern const unsigned vr_ioc_tim_pin_count;
#ifdef __cplusplus
}
#endif
