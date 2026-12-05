// BlackPill F411CE: the modem on USART2 (the console stays on USART1).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{2, 0 * 16 + 2, 0 * 16 + 3};   // USART2: TX=PA2, RX=PA3
}  // namespace pins
