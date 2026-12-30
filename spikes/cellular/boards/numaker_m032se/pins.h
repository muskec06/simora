// NuMaker-M032SE: the modem on UART2 (the console is UART0, wired to the board's Nu-Link2-Me).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{2, 37, 36};   // TX=PC5, RX=PC4
}  // namespace pins
