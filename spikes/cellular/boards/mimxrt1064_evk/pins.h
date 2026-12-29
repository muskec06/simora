// i.MX RT1064 EVK: the modem on LPUART3 (the console is LPUART1, wired to the board's USB interface).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{3, 22, 23};   // TX=GPIO1_IO22 (D1), RX=GPIO1_IO23 (D0)
}  // namespace pins
