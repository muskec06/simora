// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The M031's RTC by its registers: FREQADJ for a crystal of 32752 Hz, so that a second of an exact 32768 Hz one is 32752 clocks; 12-hour time over midnight of a 28 February
// in a leap year; an alarm with every digit masked but the last one of the second, once in ten seconds.
// Each -D does one thing wrong: NO_ADJUST leaves FREQADJ at its reset value, NO_MASK forgets the masks, so the alarm waits for a date in the year 2000.
#include <stdio.h>
#include "NuMicro.h"

static void show(const char *what)
{
    uint32_t t = RTC->TIME, d = RTC->CAL;
    printf("%s 20%02x-%02x-%02x %02x:%02x:%02x %s, day %u, leap %u\n", what, (unsigned)(d >> 16), (unsigned)(d >> 8 & 0xFF), (unsigned)(d & 0xFF),
           (unsigned)(t >> 16 & 0x1F), (unsigned)(t >> 8 & 0xFF), (unsigned)(t & 0xFF), t & 0x200000 ? "PM" : "AM", (unsigned)RTC->WEEKDAY, (unsigned)RTC->LEAPYEAR);
}

static void wait_for(uint32_t flag)                          // idle, with the interrupt masked: it only ends the WFI
{
    RTC->INTSTS = 3;
    RTC->INTEN = flag;
    NVIC_ClearPendingIRQ(RTC_IRQn);
    while (!(RTC->INTSTS & flag))
        __WFI();
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableXtalRC(CLK_PWRCTL_LXTEN_Msk);
    CLK_WaitClockReady(CLK_STATUS_LXTSTB_Msk);
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(RTC_MODULE);
    CLK_EnableModuleClock(TMR0_MODULE);
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_HIRC, 0);
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    UART_Open(UART0, 115200);
    setvbuf(stdout, NULL, _IONBF, 0);

    __disable_irq();
    NVIC_EnableIRQ(RTC_IRQn);
    RTC_Open(NULL);
#ifndef NO_ADJUST
    RTC->FREQADJ = 0;
#endif
    TIMER0->CMP = 0xFFFFFF;
    TIMER0->CTL = TIMER_CONTINUOUS_MODE | 47;                // microseconds
    wait_for(RTC_INTSTS_TICKIF_Msk);
    TIMER0->CTL |= TIMER_CTL_CNTEN_Msk;
    wait_for(RTC_INTSTS_TICKIF_Msk);
    printf("a second is %u us\n", (unsigned)TIMER0->CNT);

    RTC->CLKFMT = 0;
    RTC->CAL = 0x240228;
    RTC->WEEKDAY = 3;                                        // a Wednesday
    RTC->TIME = 0x315958;                                    // 11:59:58 PM
    show("set to");
    wait_for(RTC_INTSTS_TICKIF_Msk);
    wait_for(RTC_INTSTS_TICKIF_Msk);
    show("now");
#ifndef NO_MASK
    RTC->TAMSK = 0x3E;
    RTC->CAMSK = 0x3F;
#endif
    RTC->TALM = 0x120003;
    RTC->CALM = 0x000101;
    for (int i = 0; i < 2; i++) {
        wait_for(RTC_INTSTS_ALMIF_Msk);
        show("alarm");
    }
    for (;;)
        __WFI();
}
