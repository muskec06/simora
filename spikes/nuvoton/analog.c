// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The M031's ADC and PWM with the driver functions of Nuvoton's package. PB2 is read every 100 ms; its voltage sets the duty of PWM0 channel 0 on PB5
// (5 kHz, counting up). PWM0 channels 2 and 3 are a pair with 1 us of dead time on PB3 and PA2; BPWM0 channel 1 gives 1 kHz on PA1.
// Each -D does one thing wrong.
#include <stdio.h>
#include "NuMicro.h"

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
#ifndef NO_CLOCK
    CLK_EnableModuleClock(ADC_MODULE);
#endif
    CLK_SetModuleClock(ADC_MODULE, CLK_CLKSEL2_ADCSEL_PCLK1, CLK_CLKDIV0_ADC(2));
    CLK_EnableModuleClock(PWM0_MODULE);
    CLK_SetModuleClock(PWM0_MODULE, CLK_CLKSEL2_PWM0SEL_PCLK0, 0);
    CLK_EnableModuleClock(BPWM0_MODULE);
    CLK_SetModuleClock(BPWM0_MODULE, CLK_CLKSEL2_BPWM0SEL_PCLK0, 0);
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPB_MFPL = SYS_GPB_MFPL_PB5MFP_PWM0_CH0 | SYS_GPB_MFPL_PB3MFP_PWM0_CH2
#ifndef NO_PIN
        | SYS_GPB_MFPL_PB2MFP_ADC0_CH2
#endif
        ;
    SYS->GPA_MFPL = SYS_GPA_MFPL_PA2MFP_PWM0_CH3 | SYS_GPA_MFPL_PA1MFP_BPWM0_CH1;
    GPIO_DISABLE_DIGITAL_PATH(PB, BIT2);
    SystemCoreClockUpdate();
    UART_Open(UART0, 115200);

    ADC_POWER_ON(ADC);
    ADC_Open(ADC, ADC_ADCR_DIFFEN_SINGLE_END, ADC_ADCR_ADMD_SINGLE, BIT2);

    PWM0->CTL1 = (PWM0->CTL1 & ~PWM_CTL1_CNTTYPE0_Msk) | PWM_UP_COUNTER;                    // 48 MHz / 9600 = 5 kHz
    PWM_SET_CNR(PWM0, 0, 9599);
    PWM_SET_CMR(PWM0, 0, 0);
    PWM_SET_OUTPUT_LEVEL(PWM0, BIT0, PWM_OUTPUT_HIGH, PWM_OUTPUT_LOW, PWM_OUTPUT_NOTHING, PWM_OUTPUT_NOTHING);

    PWM0->CTL1 |= (PWM_UP_DOWN_COUNTER << 4) | (1UL << PWM_CTL1_OUTMODE2_Pos);              // up and down: 48 MHz / (2 x 2400) = 10 kHz
    PWM_SET_CNR(PWM0, 2, 2400);
    PWM_SET_CMR(PWM0, 2, 1200);
    PWM_SET_OUTPUT_LEVEL(PWM0, BIT2, PWM_OUTPUT_NOTHING, PWM_OUTPUT_LOW, PWM_OUTPUT_NOTHING, PWM_OUTPUT_HIGH);
#ifndef NO_DEAD
    PWM_EnableDeadZone(PWM0, 2, 47);                                                        // 48 clocks: 1 us
#endif
    SYS_LockReg();

    BPWM_SET_PRESCALER(BPWM0, 0, 47);                                                       // 1 MHz / 1000
    BPWM0->CTL1 = BPWM_UP_COUNTER;
    BPWM_SET_CNR(BPWM0, 0, 999);
    BPWM_SET_CMR(BPWM0, 1, 300);
    BPWM_SET_OUTPUT_LEVEL(BPWM0, BIT1, BPWM_OUTPUT_HIGH, BPWM_OUTPUT_LOW, BPWM_OUTPUT_NOTHING, BPWM_OUTPUT_NOTHING);

    PWM_EnableOutput(PWM0, BIT0 | BIT2 | BIT3);
    PWM_Start(PWM0, BIT0 | BIT2);
    BPWM_EnableOutput(BPWM0, BIT1);
    BPWM_Start(BPWM0, BIT1);

    printf("analog\n");
    while (1) {
        ADC_CLR_INT_FLAG(ADC, ADC_ADF_INT);
        ADC_START_CONV(ADC);
        uint32_t left = 100000;
        while (!ADC_GET_INT_FLAG(ADC, ADC_ADF_INT) && --left);
        uint32_t raw = ADC_GET_CONVERSION_DATA(ADC, 2);
        PWM_SET_CMR(PWM0, 0, raw * 9600 / 4096);
        printf("raw %lu mv %lu%s\n", (unsigned long)raw, (unsigned long)(raw * 3300 / 4096), left ? "" : " time-out");
        CLK_SysTickDelay(100000);
    }
}
