// Stand-in for the tools/ioc.py tables: only USART2 (console).
#include "verino_ioc.h"
UART_HandleTypeDef huart2;
I2C_HandleTypeDef* const vr_ioc_i2c[VR_IOC_I2C_MAX] = {0};
SPI_HandleTypeDef* const vr_ioc_spi[VR_IOC_SPI_MAX] = {0};
UART_HandleTypeDef* const vr_ioc_uart[VR_IOC_UART_MAX] = {[2] = &huart2};
UART_HandleTypeDef* const vr_ioc_log_uart = &huart2;
ADC_HandleTypeDef* const vr_ioc_adc[VR_IOC_ADC_MAX] = {0};
const VrIocAdcPin vr_ioc_adc_pins[] = {{0, 0, 0}};
const unsigned vr_ioc_adc_pin_count = 0;
#if defined(HAL_TIM_MODULE_ENABLED)
TIM_HandleTypeDef* const vr_ioc_tim[VR_IOC_TIM_MAX] = {0};
#endif
const unsigned long vr_ioc_tim_clock[VR_IOC_TIM_MAX] = {0};
const VrIocTimPin vr_ioc_tim_pins[] = {{0, 0, 0, 0}};
const unsigned vr_ioc_tim_pin_count = 0;
