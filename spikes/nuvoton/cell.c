// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A thermostat on two cells, M031: power-down between two readings, the RTC's tick wakes it four times a second from the LIRC (38.4 kHz, which FREQADJ cannot make up for
// so the firmware counts ticks); the cells' voltage is read from the band-gap channel, and below 2.5 V the brown-out detector holds the chip in reset with the heater
// (PB2) off. It says why it started.
// Each -D does one thing wrong: NO_RESET lets the chip run on below the level, FIXED_3V3 takes AVDD as 3.3 V, NO_ADJUST takes the LIRC's ticks for quarters of a second.
#include <stdio.h>
#include "NuMicro.h"

static volatile int ticks;

void RTC_IRQHandler(void)
{
    RTC_CLEAR_TICK_INT_FLAG();
    ticks++;
}

static uint32_t cell_mv(void)
{
    FMC_Open();
    uint32_t factory = FMC_ReadUID(0x70 / 4) & 0xFFF;           // the band gap at AVDD = 3072 mV
    ADC_START_CONV(ADC);
    while (ADC_IS_BUSY(ADC))
        ;
    uint32_t now = ADC_GET_CONVERSION_DATA(ADC, 29);
#ifdef FIXED_3V3
    (void)factory;
    (void)now;
    return 3300;
#else
    return 3072 * factory / now;
#endif
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableXtalRC(CLK_PWRCTL_LIRCEN_Msk);
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(RTC_MODULE);
    CLK_EnableModuleClock(ADC_MODULE);
    CLK_SetModuleClock(ADC_MODULE, CLK_CLKSEL2_ADCSEL_HIRC, CLK_CLKDIV0_ADC(4));
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    UART_Open(UART0, 115200);
    setvbuf(stdout, NULL, _IONBF, 0);

    SYS_SET_BOD_LEVEL(SYS_BODCTL_BODVL_2_5V);
#ifdef NO_RESET
    SYS_DISABLE_BOD_RST();
#else
    SYS_ENABLE_BOD_RST();
#endif
    SYS_ENABLE_BOD();
    uint32_t why = SYS->RSTSTS;
    SYS->RSTSTS = why;
    printf("start after %s\n", why & SYS_RSTSTS_BODRF_Msk ? "low cells" : why & SYS_RSTSTS_LVRF_Msk ? "empty cells" : "power-on");

    ADC_POWER_ON(ADC);
    ADC_Open(ADC, ADC_ADCR_DIFFEN_SINGLE_END, ADC_ADCR_ADMD_SINGLE, 1u << 29);

    RTC_CLKSRCSEL(1);
    if (RTC_Open(NULL))
        printf("no RTC\n");
    RTC_SetTickPeriod(RTC_TICK_1_4_SEC);
    RTC_CLEAR_TICK_INT_FLAG();
    RTC_EnableInt(RTC_INTEN_TICKIEN_Msk);
    NVIC_EnableIRQ(RTC_IRQn);
    GPIO_SetMode(PB, BIT2, GPIO_MODE_OUTPUT);
    PB2 = 1;                                                 // the heater

    for (uint32_t quarters = 0, said = 0;;) {
        UART_WAIT_TX_EMPTY(UART0);
        CLK_PowerDown();
        quarters = ticks;
#ifdef NO_ADJUST
        uint32_t ms = quarters * 250;
#else
        uint32_t ms = quarters * 8192 * 10 / 384;            // a tick is 8192 clocks of 38.4 kHz
#endif
        if (ms / 1000 != said) {
            said = ms / 1000;
            printf("%u s, cells %u mV\n", (unsigned)said, (unsigned)cell_mv());
        }
    }
}
