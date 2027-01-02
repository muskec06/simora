// NXP's MCUXpresso drivers alone on the MIMXRT1064-EVK, the way its examples use them: the clocks for 600 MHz as the Clocks tool writes them, a PIT interrupt
// each 100 ms, the button (GPIO5_IO00) with an interrupt, LPUART1 with received bytes by interrupt, and an LIS3DH accelerometer on LPI2C1.
#include <stdio.h>
#include <string.h>
#include "fsl_clock.h"
#include "fsl_gpio.h"
#include "fsl_iomuxc.h"
#include "fsl_lpi2c.h"
#include "fsl_lpuart.h"
#include "fsl_pit.h"

static volatile uint32_t ms, ticks, presses;
static volatile char line[32];
static volatile uint32_t got, lines;

void SysTick_Handler(void) { ms++; }

void PIT_IRQHandler(void) {
    PIT_ClearStatusFlags(PIT, kPIT_Chnl_0, kPIT_TimerFlag);
    ticks++;
    __DSB();
}

void GPIO5_Combined_0_15_IRQHandler(void) {
    GPIO_PortClearInterruptFlags(GPIO5, 1u << 0);
    presses++;
    GPIO_PinWrite(GPIO1, 9, presses & 1);
    __DSB();
}

void LPUART1_IRQHandler(void) {
    while (LPUART_GetStatusFlags(LPUART1) & kLPUART_RxDataRegFullFlag) {
        char c = LPUART_ReadByte(LPUART1);
        if (c == '\n') { line[got] = 0; got = 0; lines++; }
        else if (got < sizeof line - 1) line[got++] = c;
    }
    __DSB();
}

static void say(const char *text) { LPUART_WriteBlocking(LPUART1, (const uint8_t *)text, strlen(text)); }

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

static void pins(void) {
    CLOCK_EnableClock(kCLOCK_Iomuxc);
    CLOCK_EnableClock(kCLOCK_IomuxcSnvs);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_12_LPUART1_TX, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_13_LPUART1_RX, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_00_LPI2C1_SCL, 1);
#ifndef NO_SDA
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_01_LPI2C1_SDA, 1);
#endif
    IOMUXC_SetPinConfig(IOMUXC_GPIO_AD_B1_00_LPI2C1_SCL, 0xD8B0);
    IOMUXC_SetPinConfig(IOMUXC_GPIO_AD_B1_01_LPI2C1_SDA, 0xD8B0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_09_GPIO1_IO09, 0);
    IOMUXC_SetPinMux(IOMUXC_SNVS_WAKEUP_GPIO5_IO00, 0);
    IOMUXC_SetPinConfig(IOMUXC_SNVS_WAKEUP_GPIO5_IO00, 0x01B0A0);
}

int main(void) {
    char text[80];
    clocks();
    pins();
    SysTick_Config(SystemCoreClock / 1000);

    lpuart_config_t uart;
    LPUART_GetDefaultConfig(&uart);
    uart.baudRate_Bps = 115200;
    uart.enableTx = uart.enableRx = true;
    const uint32_t uart_hz = CLOCK_GetPllFreq(kCLOCK_PllUsb1) / 6 / (CLOCK_GetDiv(kCLOCK_UartDiv) + 1);   // as in NXP's board.c
    const status_t uart_ok = LPUART_Init(LPUART1, &uart, uart_hz);
    LPUART_EnableInterrupts(LPUART1, kLPUART_RxDataRegFullInterruptEnable);
    EnableIRQ(LPUART1_IRQn);
    snprintf(text, sizeof text, "core %lu, perclk %lu, uart %lu %s\r\n", SystemCoreClock, CLOCK_GetFreq(kCLOCK_PerClk), uart_hz, uart_ok ? "refused" : "ok");
    say(text);

    gpio_pin_config_t led = {kGPIO_DigitalOutput, 0, kGPIO_NoIntmode}, button = {kGPIO_DigitalInput, 0, kGPIO_IntFallingEdge};
    GPIO_PinInit(GPIO1, 9, &led);
    GPIO_PinInit(GPIO5, 0, &button);
    GPIO_PortClearInterruptFlags(GPIO5, 1u << 0);
    GPIO_PortEnableInterrupts(GPIO5, 1u << 0);
    EnableIRQ(GPIO5_Combined_0_15_IRQn);

    lpi2c_master_config_t i2c;
    LPI2C_MasterGetDefaultConfig(&i2c);
    i2c.baudRate_Hz = 400000;
    LPI2C_MasterInit(LPI2C1, &i2c, CLOCK_GetFreq(kCLOCK_Usb1PllClk) / 8);
    lpi2c_master_handle_t handle;
    LPI2C_MasterTransferCreateHandle(LPI2C1, &handle, NULL, NULL);
    uint8_t who = 0;
    lpi2c_master_transfer_t ask = {.slaveAddress = 0x18, .direction = kLPI2C_Read, .subaddress = 0x0F, .subaddressSize = 1, .data = &who, .dataSize = 1};
    status_t ok = LPI2C_MasterTransferBlocking(LPI2C1, &ask);
    snprintf(text, sizeof text, "accel %ld: 0x%02x\r\n", (long)ok, who);
    say(text);
    who = 0;
    ok = LPI2C_MasterTransferNonBlocking(LPI2C1, &handle, &ask);      // the same by interrupt
    for (uint32_t from = ms; handle.state && ms - from < 20;) {}
    snprintf(text, sizeof text, "by interrupt %ld: 0x%02x\r\n", (long)ok, who);
    say(text);

    pit_config_t pit;
    PIT_GetDefaultConfig(&pit);
    PIT_Init(PIT, &pit);
    PIT_SetTimerPeriod(PIT, kPIT_Chnl_0, USEC_TO_COUNT(100000, CLOCK_GetFreq(kCLOCK_PerClk)));
    PIT_EnableInterrupts(PIT, kPIT_Chnl_0, kPIT_TimerInterruptEnable);
    EnableIRQ(PIT_IRQn);
    const uint32_t from = ms;
    PIT_StartTimer(PIT, kPIT_Chnl_0);

    for (uint32_t seen = 0, pressed = 0, heard = 0;;) {
        if (ticks / 5 != seen) {
            seen = ticks / 5;
            snprintf(text, sizeof text, "tick %lu at %lu ms\r\n", ticks, ms - from);
            say(text);
        }
        if (presses != pressed) {
            pressed = presses;
            snprintf(text, sizeof text, "pressed %lu\r\n", pressed);
            say(text);
        }
        if (lines != heard) {
            heard = lines;
            snprintf(text, sizeof text, "heard: %s\r\n", (const char *)line);
            say(text);
        }
    }
}
