// NUCLEO-C071RB: the modem on USART1 (the console is the ST-Link's USART2).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{1, 0 * 16 + 9, 0 * 16 + 10};   // USART1: TX=PA9, RX=PA10
}  // namespace pins
