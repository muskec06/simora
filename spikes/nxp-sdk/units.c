// NXP's own drivers against the units of the i.MX RT1064, each when its name comes over LPUART1: spi, adc, pwm, can, gpt, wdog, srtc, i2c.
#include <stdio.h>
#include "clocks.h"
#include "fsl_adc.h"
#include "fsl_flexcan.h"
#include "fsl_gpt.h"
#include "fsl_iomuxc.h"
#include "fsl_lpi2c.h"
#include "fsl_lpspi.h"
#include "fsl_pwm.h"
#include "fsl_snvs_lp.h"
#include "fsl_src.h"
#include "fsl_wdog.h"

#ifdef WRONG                                  // one mistake in each unit, for the twins
#define OR_WRONG(right, wrong) (wrong)
#else
#define OR_WRONG(right, wrong) (right)
#endif

static volatile uint32_t ms;
static char text[128];
#define SAY(...) (snprintf(text, sizeof text, __VA_ARGS__), say(text))

void SysTick_Handler(void) { ms++; }

static void wait_ms(uint32_t n) { for (const uint32_t from = ms; ms - from < n;) {} }

static volatile bool spi_done;
static void on_spi(LPSPI_Type *base, lpspi_master_handle_t *handle, status_t status, void *user) { spi_done = status == kStatus_Success; }

static void spi(void) {                      // a W25Q32 on LPSPI1, chip select PCS0
    lpspi_master_config_t c;
    LPSPI_MasterGetDefaultConfig(&c);
    c.baudRate = 10000000;
    c.whichPcs = kLPSPI_Pcs0;
    LPSPI_MasterInit(LPSPI1, &c, CLOCK_GetFreq(kCLOCK_Usb1PllPfd0Clk) / (CLOCK_GetDiv(kCLOCK_LpspiDiv) + 1));
    uint8_t tx[4] = {0x9F}, rx[4] = {0};
    lpspi_transfer_t t = {.txData = tx, .rxData = rx, .dataSize = 4, .configFlags = kLPSPI_MasterPcs0 | kLPSPI_MasterPcsContinuous | kLPSPI_MasterByteSwap};
    status_t e = LPSPI_MasterTransferBlocking(LPSPI1, &t);
    SAY("spi %ld: %02x %02x %02x\r\n", (long)e, rx[1], rx[2], rx[3]);
    static lpspi_master_handle_t handle;
    LPSPI_MasterTransferCreateHandle(LPSPI1, &handle, on_spi, NULL);
    memset(rx, 0, sizeof rx);
    e = LPSPI_MasterTransferNonBlocking(LPSPI1, &handle, &t);
    for (const uint32_t from = ms; !spi_done && ms - from < 20;) {}
    SAY("spi irq %ld %d: %02x %02x %02x\r\n", (long)e, spi_done, rx[1], rx[2], rx[3]);
}

static void adc(void) {
    adc_config_t c;
    ADC_GetDefaultConfig(&c);
    ADC_Init(ADC1, &c);
    ADC_EnableHardwareTrigger(ADC1, OR_WRONG(false, true));
    const status_t cal = ADC_DoAutoCalibration(ADC1);
    uint32_t v[2];
    const uint8_t channel[2] = {0, 15};
    for (int i = 0; i < 2; i++) {
        adc_channel_config_t ch = {.channelNumber = channel[i]};
        ADC_SetChannelConfig(ADC1, 0, &ch);
        while (!ADC_GetChannelStatusFlags(ADC1, 0)) {}
        v[i] = ADC_GetChannelConversionValue(ADC1, 0);
    }
    SAY("adc %ld: %lu %lu mV\r\n", (long)cal, (v[0] * 3300 + 2047) / 4095, (v[1] * 3300 + 2047) / 4095);
}

static void pwm(void) {                      // PWM1, submodule 3, A: centre-aligned as in NXP's example
    pwm_config_t c;
    PWM_GetDefaultConfig(&c);
    c.reloadLogic = kPWM_ReloadPwmFullCycle;
    c.prescale = kPWM_Prescale_Divide_4;
    status_t e = PWM_Init(PWM1, kPWM_Module_3, &c);
    pwm_signal_param_t s = {.pwmChannel = kPWM_PwmA, .level = kPWM_HighTrue, .dutyCyclePercent = 30, .pwmchannelenable = OR_WRONG(true, false)};
    e |= PWM_SetupPwm(PWM1, kPWM_Module_3, &s, 1, kPWM_SignedCenterAligned, 2000, CLOCK_GetFreq(kCLOCK_IpgClk));
    PWM_SetPwmLdok(PWM1, kPWM_Control_Module_3, true);
    PWM_StartTimer(PWM1, kPWM_Control_Module_3);
    SAY("pwm %ld\r\n", (long)e);
    wait_ms(100);
    PWM_UpdatePwmDutycycle(PWM1, kPWM_Module_3, kPWM_PwmA, kPWM_SignedCenterAligned, 75);
    PWM_SetPwmLdok(PWM1, kPWM_Control_Module_3, true);
    SAY("pwm 75\r\n");
}

static volatile bool can_got;
static void on_can(CAN_Type *base, flexcan_handle_t *handle, status_t status, uint64_t result, void *user) { can_got |= status == kStatus_FLEXCAN_RxIdle; }

static void can(void) {
    flexcan_config_t c;
    FLEXCAN_GetDefaultConfig(&c);
    c.bitRate = 500000;
    FLEXCAN_Init(CAN1, &c, CLOCK_GetFreq(kCLOCK_Usb1PllClk) / 8 / (CLOCK_GetDiv(kCLOCK_CanDiv) + 1));
    const flexcan_rx_mb_config_t rx = {.id = FLEXCAN_ID_STD(OR_WRONG(0x321, 0x322)), .format = kFLEXCAN_FrameFormatStandard, .type = kFLEXCAN_FrameTypeData};
    FLEXCAN_SetRxMbConfig(CAN1, 9, &rx, true);
    FLEXCAN_SetTxMbConfig(CAN1, 8, true);
    static flexcan_handle_t handle;
    FLEXCAN_TransferCreateHandle(CAN1, &handle, on_can, NULL);
    flexcan_frame_t in, out = {.id = FLEXCAN_ID_STD(0x123), .format = kFLEXCAN_FrameFormatStandard, .type = kFLEXCAN_FrameTypeData, .length = 3,
                               .dataByte0 = 0x11, .dataByte1 = 0x22, .dataByte2 = 0x33};
    flexcan_mb_transfer_t get = {.frame = &in, .mbIdx = 9};
    FLEXCAN_TransferReceiveNonBlocking(CAN1, &handle, &get);
    const status_t e = FLEXCAN_TransferSendBlocking(CAN1, 8, &out);
    SAY("can sent %ld\r\n", (long)e);
    for (const uint32_t from = ms; !can_got && ms - from < 1000;) {}
    SAY("can got %d: %lx %u %02x %02x\r\n", can_got, (unsigned long)(in.id >> CAN_ID_STD_SHIFT), in.length, in.dataByte0, in.dataByte1);
}

static void gpt(void) {                      // GPT2 at PERCLK / 75 = 1 MHz
    gpt_config_t c;
    GPT_GetDefaultConfig(&c);
    c.divider = CLOCK_GetFreq(kCLOCK_PerClk) / 1000000;
    GPT_Init(GPT2, &c);
    GPT_SetOutputCompareValue(GPT2, kGPT_OutputCompare_Channel1, 50000);
    const uint32_t from = ms;
    GPT_StartTimer(GPT2);
    while (!GPT_GetStatusFlags(GPT2, kGPT_OutputCompare1Flag) && ms - from < 200) {}
    SAY("gpt %lu ms, count %lu\r\n", ms - from, GPT_GetCurrentTimerCount(GPT2) / 1000);
}

static void wdog(void) {
    wdog_config_t c;
    WDOG_GetDefaultConfig(&c);
    c.timeoutValue = 1;                      // (1 + 1) * 0.5 s
    WDOG_Init(WDOG1, &c);
    wait_ms(OR_WRONG(600, 1600));
    WDOG_Refresh(WDOG1);
    SAY("wdog fed\r\n");
    for (;;) {}
}

static void srtc(void) {
    snvs_lp_srtc_config_t c;
    SNVS_LP_SRTC_GetDefaultConfig(&c);
    SNVS_LP_Init(SNVS);
    SNVS_LP_SRTC_Init(SNVS, &c);
    snvs_lp_srtc_datetime_t t = {.year = 2028, .month = 2, .day = 28, .hour = 23, .minute = 59, .second = 58};
    const status_t e = SNVS_LP_SRTC_SetDatetime(SNVS, &t);
    SNVS_LP_SRTC_StartTimer(SNVS);
    wait_ms(3000);
    SNVS_LP_SRTC_GetDatetime(SNVS, &t);
    SAY("srtc %ld: %u-%02u-%02u %02u:%02u:%02u\r\n", (long)e, t.year, t.month, t.day, t.hour, t.minute, t.second);
}

static status_t reg(uint8_t address, lpi2c_direction_t way, uint8_t at, uint8_t *data, size_t n) {
    lpi2c_master_transfer_t t = {.slaveAddress = address, .direction = way, .subaddress = at, .subaddressSize = 1, .data = data, .dataSize = n};
    return LPI2C_MasterTransferBlocking(LPI2C1, &t);
}

static void i2c(void) {                      // an LIS3DH: a write, its read back, six bytes at once, and an address nobody has
    lpi2c_master_config_t c;
    LPI2C_MasterGetDefaultConfig(&c);
    c.baudRate_Hz = 400000;
    LPI2C_MasterInit(LPI2C1, &c, CLOCK_GetFreq(kCLOCK_Usb1PllClk) / 8);
    uint8_t set = OR_WRONG(0x57, 0x07),      // 0x07: power-down, no rate
            back = 0, xyz[6] = {0};
    const status_t w = reg(0x18, kLPI2C_Write, 0x20, &set, 1), r = reg(0x18, kLPI2C_Read, 0x20, &back, 1);
    wait_ms(20);
    const status_t m = reg(0x18, kLPI2C_Read, 0x28 | 0x80, xyz, 6), nobody = reg(0x50, kLPI2C_Write, 0, &set, 1), after = reg(0x18, kLPI2C_Read, 0x0F, &back, 1);
    SAY("i2c %ld %ld %ld: z %d; nobody %ld; after %ld %02x\r\n", (long)w, (long)r, (long)m, (int16_t)(xyz[4] | xyz[5] << 8) / 16, (long)nobody, (long)after, back);
}

static void pins(void) {
    CLOCK_EnableClock(kCLOCK_Iomuxc);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_12_LPUART1_TX, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_13_LPUART1_RX, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_00_LPI2C1_SCL, 1);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_01_LPI2C1_SDA, 1);
    IOMUXC_SetPinConfig(IOMUXC_GPIO_AD_B1_00_LPI2C1_SCL, 0xD8B0);
    IOMUXC_SetPinConfig(IOMUXC_GPIO_AD_B1_01_LPI2C1_SDA, 0xD8B0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_SD_B0_00_LPSPI1_SCK, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_SD_B0_01_LPSPI1_PCS0, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_SD_B0_02_LPSPI1_SDO, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_SD_B0_03_LPSPI1_SDI, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B0_10_FLEXPWM1_PWMA03, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_08_FLEXCAN1_TX, 1);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_09_FLEXCAN1_RX, 1);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_11_GPIO1_IO27, 0);
    IOMUXC_SetPinMux(IOMUXC_GPIO_AD_B1_10_GPIO1_IO26, 0);
    CLOCK_InitUsb1Pfd(kCLOCK_Pfd0, 33);      // 261.8 MHz for LPSPI, over 8
    CLOCK_SetMux(kCLOCK_LpspiMux, 1);
    CLOCK_SetDiv(kCLOCK_LpspiDiv, 7);
    CLOCK_SetMux(kCLOCK_CanMux, 0);          // PLL3 / 8 = 60 MHz, over 2
    CLOCK_SetDiv(kCLOCK_CanDiv, 1);
}

int main(void) {
    static const struct { const char *name; void (*run)(void); } units[] = {
        {"spi", spi}, {"adc", adc}, {"pwm", pwm}, {"can", can}, {"gpt", gpt}, {"wdog", wdog}, {"srtc", srtc}, {"i2c", i2c}};
    clocks();
    pins();
    SysTick_Config(SystemCoreClock / 1000);
    lpuart_config_t uart;
    LPUART_GetDefaultConfig(&uart);
    uart.enableTx = uart.enableRx = true;
    LPUART_Init(LPUART1, &uart, 80000000);
    SAY("units: reset %lx, wdog %x\r\n", (unsigned long)SRC_GetResetStatusFlags(SRC), WDOG_GetStatusFlags(WDOG1));
    SRC_ClearResetStatusFlags(SRC, ~0u);
    for (char name[8];;) {
        uint32_t n = 0;
        for (uint8_t c; LPUART_ReadBlocking(LPUART1, &c, 1) == kStatus_Success && c != '\n';) if (n < sizeof name - 1) name[n++] = (char)c;
        name[n] = 0;
        for (uint32_t i = 0; i < ARRAY_SIZE(units); i++) if (!strcmp(units[i].name, name)) units[i].run();
    }
}
