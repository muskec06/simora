// NUCLEO-H743ZI: the modem on USART1 (the console is the ST-Link's USART3).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{1, 1 * 16 + 6, 1 * 16 + 7};   // USART1: TX=PB6 (D1), RX=PB7 (D0)
}  // namespace pins
