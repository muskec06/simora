// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// TIMER0 turns the LED (PB14) twice a second, a button (PB5 to ground, external interrupt 0) counts, UART0 (PB12, PB13) tells both.
#include <stdio.h>
#include "NuMicro.h"

static volatile uint32_t ticks, presses;

void TMR0_IRQHandler(void)
{
    TIMER_ClearIntFlag(TIMER0);
    PB14 ^= 1;
    ticks++;
}

void EINT024_IRQHandler(void)
{
    if (GPIO_GET_INT_FLAG(PB, BIT5)) {
        GPIO_CLR_INT_FLAG(PB, BIT5);
        presses++;
    }
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(TMR0_MODULE);
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_HIRC, 0);
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPB_MFPL = (SYS->GPB_MFPL & ~SYS_GPB_MFPL_PB5MFP_Msk) | SYS_GPB_MFPL_PB5MFP_INT0;
    SYS_LockReg();
    UART_Open(UART0, 115200);
    printf("own: ready\n");

    GPIO_SetMode(PB, BIT14, GPIO_MODE_OUTPUT);
    GPIO_SetMode(PB, BIT5, GPIO_MODE_INPUT);
    GPIO_SET_DEBOUNCE_TIME(GPIO_DBCTL_DBCLKSRC_LIRC, GPIO_DBCTL_DBCLKSEL_256);   // two samples, 6.7 ms apart
    GPIO_ENABLE_DEBOUNCE(PB, BIT5);
    GPIO_EnableInt(PB, 5, GPIO_INT_FALLING);
    NVIC_EnableIRQ(EINT024_IRQn);

    TIMER_Open(TIMER0, TIMER_PERIODIC_MODE, 2);
    TIMER_EnableInt(TIMER0);
    NVIC_EnableIRQ(TMR0_IRQn);
    TIMER_Start(TIMER0);

    uint32_t told = 0;
    while (1) {
        __WFI();
        if (presses != told) {
            told = presses;
            printf("button %lu\n", (unsigned long)told);
        }
    }
}
