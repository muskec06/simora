// The clocks for 600 MHz as NXP's Clocks tool writes them for the MIMXRT1064-EVK, and a line to LPUART1.
#pragma once
#include <string.h>
#include "fsl_clock.h"
#include "fsl_lpuart.h"

static inline void say(const char *text) { LPUART_WriteBlocking(LPUART1, (const uint8_t *)text, strlen(text)); }

static void clocks(void) {
    CLOCK_SetRtcXtalFreq(32768);
    CLOCK_SetXtalFreq(24000000);
    CCM_ANALOG->MISC0_SET = CCM_ANALOG_MISC0_OSC_XTALOK_EN_MASK;
    CLOCK_InitExternalClk(0);
    CLOCK_InitRcOsc24M();
    CLOCK_SwitchOsc(kCLOCK_XtalOsc);
    CLOCK_SetMux(kCLOCK_PeriphClk2Mux, 1);   // the crystal while the PLL is set
    CLOCK_SetMux(kCLOCK_PeriphMux, 1);
    DCDC->REG3 = (DCDC->REG3 & ~DCDC_REG3_TRG_MASK) | DCDC_REG3_TRG(0x12);   // 1.25 V for 600 MHz
    while (!(DCDC->REG0 & DCDC_REG0_STS_DC_OK_MASK)) {}
    CLOCK_SetDiv(kCLOCK_AhbDiv, 0);
    CLOCK_SetDiv(kCLOCK_IpgDiv, 3);
    CLOCK_SetDiv(kCLOCK_ArmDiv, 1);
    CLOCK_DisableClock(kCLOCK_Pit);
    CLOCK_SetMux(kCLOCK_PerclkMux, 0);       // 75 MHz for the PIT: the bus clock over 2
    CLOCK_SetDiv(kCLOCK_PerclkDiv, 1);
    const clock_arm_pll_config_t arm = {.loopDivider = 100};
    CLOCK_InitArmPll(&arm);
    CLOCK_SetMux(kCLOCK_PrePeriphMux, 3);
    CLOCK_SetMux(kCLOCK_PeriphMux, 0);
    CLOCK_SetMux(kCLOCK_UartMux, 0);
    CLOCK_SetDiv(kCLOCK_UartDiv, 0);
    CLOCK_SetMux(kCLOCK_Lpi2cMux, 0);
    CLOCK_SetDiv(kCLOCK_Lpi2cDiv, 0);
    SystemCoreClock = CLOCK_GetFreq(kCLOCK_CpuClk);
}
