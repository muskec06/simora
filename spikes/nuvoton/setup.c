// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// What an M031 asks of its firmware before a unit works: the register lock, a unit's clock, a pin's function. Each -D forgets one of them.
#include <stdio.h>
#include "NuMicro.h"

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
#ifndef NO_CLOCK
    CLK_EnableModuleClock(TMR0_MODULE);
#endif
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_HIRC, 0);
#ifndef NO_PIN
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
#endif
#ifdef LOCKED
    SYS_LockReg();
#endif
    CLK->PLLCTL = CLK_PLLCTL_PLLSRC_HIRC_DIV4 | CLK_PLLCTL_NR(3) | CLK_PLLCTL_NF(66) | CLK_PLLCTL_NO_4;   // 12 MHz x 66 / 3 / 4 = 66 MHz
    SYS_LockReg();
    SystemCoreClockUpdate();                                             // the package starts with 96 MHz in this variable, the chip with 48
    UART_Open(UART0, 115200);
    printf("setup\n");
    printf("pll %lu\n", (unsigned long)CLK_GetPLLClockFreq());
    TIMER0->CMP = 0xFFFFFF;
    TIMER0->CTL = TIMER_CTL_CNTEN_Msk | TIMER_PERIODIC_MODE | 47;                                          // 1 MHz
    CLK_SysTickDelay(5000);
    uint32_t us = TIMER0->CNT;
    printf("timer %s\n", us >= 4950 && us <= 5100 ? "ok" : us ? "wrong" : "stands");
    while (1);
}
