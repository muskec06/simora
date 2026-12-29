// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Three signals measured by the M031FB0AE: a flow meter's pulses (YF-S201, 7.5 Hz for each litre a minute) counted by TIMER0 on TM0 (PB5), the pulse of a remote control
// captured by TIMER1 on TM1_EXT (PB14), the duty of a fan's PWM captured by PWM0 channel 2 (PB3). Console on UART0 (PB12, PB13).
// With LIRC it measures the 38.4 kHz oscillator instead, by TIMER1's internal capture; NO_SOURCE leaves the capture on the pin.
// Each other -D does one thing wrong: NO_TM0 leaves PB5 a GPIO, ONE_EDGE captures rising edges only and so measures the period, NO_CAPINEN forgets the capture input of the PWM unit.
#include <stdio.h>
#include "NuMicro.h"

static volatile uint32_t rise, width, low, high;

void TMR1_IRQHandler(void)
{
    uint32_t at = TIMER_GetCaptureData(TIMER1);
    TIMER_ClearCaptureIntFlag(TIMER1);
#ifdef ONE_EDGE
    width = (at - rise) & 0xFFFFFF;
    rise = at;
#else
    if (PB14)
        rise = at;
    else
        width = (at - rise) & 0xFFFFFF;                  // us
#endif
}

void PWM0_IRQHandler(void)                               // the counter starts again at every edge: what is captured is the time since the one before
{
    uint32_t why = PWM0->CAPIF & (PWM_CAPIF_CRLIF2_Msk | PWM_CAPIF_CFLIF2_Msk);
    PWM0->CAPIF = why;
    if (why & PWM_CAPIF_CRLIF2_Msk)
        low = 0xFFFF - PWM_GET_CAPTURE_RISING_DATA(PWM0, 2);
    if (why & PWM_CAPIF_CFLIF2_Msk)
        high = 0xFFFF - PWM_GET_CAPTURE_FALLING_DATA(PWM0, 2);
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(TMR0_MODULE);
    CLK_EnableModuleClock(TMR1_MODULE);
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_PCLK0, 0);
    CLK_SetModuleClock(TMR1_MODULE, CLK_CLKSEL1_TMR1SEL_PCLK0, 0);
    CLK_EnableModuleClock(PWM0_MODULE);
    CLK_SetModuleClock(PWM0_MODULE, CLK_CLKSEL2_PWM0SEL_PCLK0, 0);
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD | SYS_GPB_MFPH_PB14MFP_TM1_EXT;
    SYS->GPB_MFPL = SYS_GPB_MFPL_PB3MFP_PWM0_CH2;
#ifndef NO_TM0
    SYS->GPB_MFPL |= SYS_GPB_MFPL_PB5MFP_TM0;
#endif
    UART_Open(UART0, 115200);
    setvbuf(stdout, NULL, _IONBF, 0);

    TIMER_Open(TIMER0, TIMER_CONTINUOUS_MODE, 1);
    TIMER_SET_PRESCALE_VALUE(TIMER0, 0);
    TIMER_SET_CMP_VALUE(TIMER0, TIMER_CMP_MAX_VALUE);
    TIMER_EnableEventCounter(TIMER0, TIMER_COUNTER_RISING_EDGE);
    TIMER_Start(TIMER0);

#ifdef LIRC
    CLK_EnableXtalRC(CLK_PWRCTL_LIRCEN_Msk);
    CLK_WaitClockReady(CLK_STATUS_LIRCSTB_Msk);
    TIMER1->CTL = TIMER_CONTINUOUS_MODE;
    TIMER1->CMP = TIMER_CMP_MAX_VALUE;
#ifndef NO_SOURCE
    TIMER1->CTL |= TIMER_CTL_CAPSRC_Msk;
#endif
    TIMER1->EXTCTL = 5 << TIMER_EXTCTL_INTERCAPSEL_Pos | TIMER_CAPTURE_COUNTER_RESET_MODE | TIMER_CAPTURE_RISING_EDGE | TIMER_EXTCTL_CAPEN_Msk;
    TIMER_Start(TIMER1);
    for (;;) {
        TIMER_ClearCaptureIntFlag(TIMER1);
        CLK_SysTickDelay(1000);
        TIMER_ClearCaptureIntFlag(TIMER1);               // the first value was from a longer time
        CLK_SysTickDelay(100);
        unsigned count = TIMER_GetCaptureData(TIMER1);
        printf("LIRC %u Hz\n", count ? (unsigned)(CLK_GetPCLK0Freq() / count) : 0);
        CLK_SysTickDelay(200000);
    }
#endif
    TIMER_Open(TIMER1, TIMER_CONTINUOUS_MODE, 1);
    TIMER_SET_PRESCALE_VALUE(TIMER1, CLK_GetPCLK0Freq() / 1000000 - 1);
    TIMER_SET_CMP_VALUE(TIMER1, TIMER_CMP_MAX_VALUE);
#ifdef ONE_EDGE
    TIMER_EnableCapture(TIMER1, TIMER_CAPTURE_FREE_COUNTING_MODE, TIMER_CAPTURE_RISING_EDGE);
#else
    TIMER_EnableCapture(TIMER1, TIMER_CAPTURE_FREE_COUNTING_MODE, TIMER_CAPTURE_FALLING_AND_RISING_EDGE);
#endif
    TIMER_EnableCaptureInt(TIMER1);
    NVIC_EnableIRQ(TMR1_IRQn);
    TIMER_Start(TIMER1);

    PWM_ConfigCaptureChannel(PWM0, 2, 1000, 0);          // about 1 us, counting down from 0xFFFF
    PWM_EnableCapture(PWM0, PWM_CH_2_MASK);
#ifdef NO_CAPINEN
    PWM0->CAPINEN = 0;
#endif
    PWM0->CAPCTL |= PWM_CAPCTL_FCRLDEN2_Msk | PWM_CAPCTL_RCRLDEN2_Msk;
    PWM_EnableCaptureInt(PWM0, 2, PWM_CAPTURE_INT_RISING_LATCH | PWM_CAPTURE_INT_FALLING_LATCH);
    NVIC_EnableIRQ(PWM0_IRQn);
    PWM_Start(PWM0, PWM_CH_2_MASK);

    for (uint32_t before = 0;;) {
        for (int i = 0; i < 2; i++)
            CLK_SysTickDelay(250000);
        uint32_t now = TIMER_GetCounter(TIMER0), tenths = (now - before) * 2 * 10 * 2 / 15;       // Hz / 7.5
        before = now;
        printf("flow %u.%u l/min, pulse %u us, fan %u %%\n", (unsigned)(tenths / 10), (unsigned)(tenths % 10), (unsigned)width, (unsigned)(high + low ? (100 * high + 50) / (high + low) : 0));
    }
}
