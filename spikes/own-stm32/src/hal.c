/* The buses through ST's own HAL, each one polled, by interrupt and by DMA, without Verino. A 24LC256 on I2C1 (0x50), a W25Q32 on SPI1 (CS PA4), the
 * console both ways, ADC1 on PA0 and PA1, TIM1 CH1 on PA8. A line per row: "I2C POLL ok", or what was wrong. */
#include <stdio.h>
#include <string.h>
#include "family.h"

enum { POLL, IT, DMA };
static const char *const HOW[] = {"POLL", "IT", "DMA"};

static UART_HandleTypeDef uart;
static I2C_HandleTypeDef i2c;
static SPI_HandleTypeDef spi;
static ADC_HandleTypeDef adc;
static TIM_HandleTypeDef tim;
static DMA_HandleTypeDef tx, rx;
static volatile int converted, pulses;

void SysTick_Handler(void) { HAL_IncTick(); }

/* Which DMA each request has: a stream and channel (F4, F7), a channel (F1, L4), or any channel and a request number (DMAMUX). */
#if defined(STM32F4) || defined(STM32F7)
#define D(name, dma, stream, channel) static void name(DMA_HandleTypeDef *h) { h->Instance = DMA##dma##_Stream##stream; h->Init.Channel = DMA_CHANNEL_##channel; }
D(i2c_rx, 1, 0, 1) D(i2c_tx, 1, 6, 1) D(spi_rx, 2, 2, 3) D(spi_tx, 2, 3, 3) D(adc_rx, 2, 4, 0) D(tim_tx, 2, 1, 6)
#ifdef STM32F4
D(uart_rx, 2, 5, 4) D(uart_tx, 2, 7, 4)
#else
D(uart_rx, 1, 1, 4) D(uart_tx, 1, 3, 4)
#endif
#elif defined(STM32F1)
#define D(name, channel) static void name(DMA_HandleTypeDef *h) { h->Instance = DMA1_Channel##channel; }
D(i2c_rx, 7) D(i2c_tx, 6) D(spi_rx, 2) D(spi_tx, 3) D(adc_rx, 1) D(tim_tx, 2) D(uart_rx, 5) D(uart_tx, 4)
#elif defined(STM32L4)
#define D(name, channel, request) static void name(DMA_HandleTypeDef *h) { h->Instance = DMA1_Channel##channel; h->Init.Request = DMA_REQUEST_##request; }
D(i2c_rx, 7, 3) D(i2c_tx, 6, 3) D(spi_rx, 2, 1) D(spi_tx, 3, 1) D(adc_rx, 1, 0) D(tim_tx, 2, 7) D(uart_rx, 6, 2) D(uart_tx, 7, 2)
#else
#ifdef STM32H7
#define CH(n) DMA1_Stream##n
#else
#define CH(n) DMA1_Channel##n
#endif
#define D(name, channel, request) static void name(DMA_HandleTypeDef *h) { h->Instance = CH(channel); h->Init.Request = DMA_REQUEST_##request; }
D(i2c_rx, 1, I2C1_RX) D(i2c_tx, 2, I2C1_TX) D(spi_rx, 1, SPI1_RX) D(spi_tx, 2, SPI1_TX) D(adc_rx, 3, ADC1) D(tim_tx, 3, TIM1_CH1)
#ifdef STM32H7
D(uart_rx, 1, USART3_RX) D(uart_tx, 2, USART3_TX)
#else
D(uart_rx, 1, USART2_RX) D(uart_tx, 2, USART2_TX)
#endif
#endif

static void dma(DMA_HandleTypeDef *h, void (*unit)(DMA_HandleTypeDef *), uint32_t direction, uint32_t periph, uint32_t memory, uint32_t mode) {
    if (h->Instance)
        HAL_DMA_DeInit(h);
    memset(h, 0, sizeof *h);
    unit(h);
    h->Init.Direction = direction;
    h->Init.PeriphInc = DMA_PINC_DISABLE;
    h->Init.MemInc = DMA_MINC_ENABLE;
    h->Init.PeriphDataAlignment = periph;
    h->Init.MemDataAlignment = memory;
    h->Init.Mode = mode;
    h->Init.Priority = DMA_PRIORITY_LOW;
    if (HAL_DMA_Init(h) != HAL_OK)
        stop();
}

static void byte_dma(DMA_HandleTypeDef *h, void (*unit)(DMA_HandleTypeDef *), uint32_t direction) {
    dma(h, unit, direction, DMA_PDATAALIGN_BYTE, DMA_MDATAALIGN_BYTE, DMA_NORMAL);
}

/* One handler for every interrupt of the chip, from a vector table in RAM: the names differ from family to family, what the HAL does in them does not. */
#define VECTORS (16 + 160)
static uint32_t vectors[VECTORS] __attribute__((aligned(1024)));

static void any_irq(void) {
    int irq = (int)(__get_IPSR() & 0x1FF) - 16;
    if (tx.Instance)
        HAL_DMA_IRQHandler(&tx);
    if (rx.Instance)
        HAL_DMA_IRQHandler(&rx);
    if (i2c.Instance) {
#if defined(STM32G0) || defined(STM32C0)
        HAL_I2C_EV_IRQHandler(&i2c);
#else
        if (irq == I2C1_EV_IRQn)
            HAL_I2C_EV_IRQHandler(&i2c);
        if (irq == I2C1_ER_IRQn)
            HAL_I2C_ER_IRQHandler(&i2c);
#endif
    }
    if (irq == SPI1_IRQn)
        HAL_SPI_IRQHandler(&spi);
#if defined(STM32F7) || defined(STM32H7)
    if (irq == USART3_IRQn)
#elif defined(STM32F1) || defined(STM32F4)
    if (irq == USART1_IRQn)
#else
    if (irq == USART2_IRQn)
#endif
        HAL_UART_IRQHandler(&uart);
    if (adc.Instance)
        HAL_ADC_IRQHandler(&adc);
    if (tim.Instance)
        HAL_TIM_IRQHandler(&tim);
}

static void interrupts(void) {
    const uint32_t *old = (const uint32_t *)SCB->VTOR;
#if __CORTEX_M == 0U
    unsigned lines = 32;
#else
    unsigned lines = ((SCnSCB->ICTR & 0xF) + 1) * 32;
#endif
    for (unsigned i = 0; i < VECTORS; i++)
        vectors[i] = i < 16 ? old[i] : (uint32_t)any_irq;
    SCB->VTOR = (uint32_t)vectors;
    for (unsigned i = 0; i < lines && i < VECTORS - 16; i++) {
        NVIC_SetPriority((IRQn_Type)i, 1);
        NVIC_EnableIRQ((IRQn_Type)i);
    }
}

static void say(const char *text) { HAL_UART_Transmit(&uart, (const uint8_t *)text, (uint16_t)strlen(text), 100); }

static void row(const char *bus, int how, const char *wrong) {
    char line[64];
    snprintf(line, sizeof line, "%s %s %s\r\n", bus, HOW[how], wrong ? wrong : "ok");
    say(line);
}

#define WAIT(ready) ({ uint32_t t0_ = HAL_GetTick(); while (!(ready) && HAL_GetTick() - t0_ < 200) { } (ready); })

/* --- I2C: write 16 bytes to a page of the EEPROM, ask until it answers again, read them back --- */
#define I2C_READY (HAL_I2C_GetState(&i2c) == HAL_I2C_STATE_READY)
static const char *i2c_row(int how) {
    static uint8_t out[16], in[16];
    uint16_t at = (uint16_t)(0x100 + how * 64);
    HAL_StatusTypeDef st;
    for (unsigned i = 0; i < sizeof out; i++)
        out[i] = (uint8_t)(how * 50 + i * 7 + 1);
    memset(in, 0, sizeof in);
    st = how == POLL ? HAL_I2C_Mem_Write(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, out, sizeof out, 100)
         : how == IT ? HAL_I2C_Mem_Write_IT(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, out, sizeof out)
                     : HAL_I2C_Mem_Write_DMA(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, out, sizeof out);
    if (st != HAL_OK)
        return "write refused";
    if (!WAIT(I2C_READY))
        return "write never ends";
    if (HAL_I2C_GetError(&i2c))
        return "write error";
    if (HAL_I2C_IsDeviceReady(&i2c, 0xA0, 1000, 100) != HAL_OK)
        return "no answer after the write";
    st = how == POLL ? HAL_I2C_Mem_Read(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, in, sizeof in, 100)
         : how == IT ? HAL_I2C_Mem_Read_IT(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, in, sizeof in)
                     : HAL_I2C_Mem_Read_DMA(&i2c, 0xA0, at, I2C_MEMADD_SIZE_16BIT, in, sizeof in);
    if (st != HAL_OK)
        return "read refused";
    if (!WAIT(I2C_READY))
        return "read never ends";
    if (HAL_I2C_GetError(&i2c))
        return "read error";
    return memcmp(in, out, sizeof in) ? "other bytes" : NULL;
}

/* --- SPI: identify the flash, program 32 bytes, read them back in one transfer both ways --- */
#define SPI_READY (HAL_SPI_GetState(&spi) == HAL_SPI_STATE_READY)
static const char *spi_both(int how, uint8_t *out, uint8_t *in, uint16_t n) {
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_RESET);
    HAL_StatusTypeDef st = how == POLL ? HAL_SPI_TransmitReceive(&spi, out, in, n, 100)
                           : how == IT ? HAL_SPI_TransmitReceive_IT(&spi, out, in, n)
                                       : HAL_SPI_TransmitReceive_DMA(&spi, out, in, n);
    int ready = st == HAL_OK && WAIT(SPI_READY);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
    return st != HAL_OK ? "refused" : !ready ? "never ends" : HAL_SPI_GetError(&spi) ? "error" : NULL;
}

static const char *spi_out(int how, uint8_t *out, uint16_t n) {
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_RESET);
    HAL_StatusTypeDef st = how == POLL ? HAL_SPI_Transmit(&spi, out, n, 100)
                           : how == IT ? HAL_SPI_Transmit_IT(&spi, out, n)
                                       : HAL_SPI_Transmit_DMA(&spi, out, n);
    int ready = st == HAL_OK && WAIT(SPI_READY);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
    return st != HAL_OK ? "write refused" : !ready ? "write never ends" : HAL_SPI_GetError(&spi) ? "write error" : NULL;
}

static const char *spi_row(int how) {
    static uint8_t out[36], in[36];
    const char *wrong;
    memset(out, 0, sizeof out);
    out[0] = 0x9F;
    if ((wrong = spi_both(how, out, in, 4)))
        return wrong;
    if (in[1] != 0xEF || in[2] != 0x40 || in[3] != 0x16)
        return "other identity";
    out[0] = 0x06; /* write enable */
    if ((wrong = spi_out(how, out, 1)))
        return wrong;
    out[0] = 0x02; /* program a page */
    out[1] = 0;
    out[2] = (uint8_t)(1 + how);
    for (unsigned i = 4; i < sizeof out; i++)
        out[i] = (uint8_t)(how * 40 + i * 5);
    if ((wrong = spi_out(how, out, sizeof out)))
        return wrong;
    for (uint8_t ask[2] = {0x05, 0}, status[2] = {0, 1}; status[1] & 1;)
        if ((wrong = spi_both(POLL, ask, status, 2)))
            return wrong;
    uint8_t want[32];
    memcpy(want, out + 4, sizeof want);
    out[0] = 0x03;
    memset(out + 4, 0, sizeof want);
    if ((wrong = spi_both(how, out, in, sizeof out)))
        return wrong;
    return memcmp(in + 4, want, sizeof want) ? "other bytes" : NULL;
}

/* --- the console: take eight characters, give them back --- */
#define UART_READY (HAL_UART_GetState(&uart) == HAL_UART_STATE_READY)
static const char *uart_row(int how) {
    static uint8_t text[10];
    memset(text, 0, sizeof text);
    HAL_StatusTypeDef st;
    char line[32];
    snprintf(line, sizeof line, "UART %s?\r\n", HOW[how]);
    if (how == POLL) {
        say(line);
        st = HAL_UART_Receive(&uart, text, 8, 1000);
    } else { /* listening before the question is sent */
        st = how == IT ? HAL_UART_Receive_IT(&uart, text, 8) : HAL_UART_Receive_DMA(&uart, text, 8);
        say(line);
        uint32_t t0 = HAL_GetTick();
        while (!UART_READY && HAL_GetTick() - t0 < 1000) {
        }
    }
    if (st != HAL_OK)
        return how == POLL ? "nothing came" : "receive refused";
    if (!UART_READY) {
        HAL_UART_AbortReceive(&uart);
        return "nothing came";
    }
    text[8] = '\r';
    text[9] = '\n';
    st = how == POLL ? HAL_UART_Transmit(&uart, text, 10, 100) : how == IT ? HAL_UART_Transmit_IT(&uart, text, 10) : HAL_UART_Transmit_DMA(&uart, text, 10);
    if (st != HAL_OK)
        return "send refused";
    if (!WAIT(UART_READY)) {
        HAL_UART_AbortTransmit(&uart);
        return "send never ends";
    }
    return NULL;
}

/* --- ADC: one channel polled and by interrupt; two channels over and over into a ring by DMA --- */
void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *h) {
    (void)h;
    converted++;
}

#if defined(STM32L4)
#define CH_A ADC_CHANNEL_5
#define CH_B ADC_CHANNEL_6
#define SAMPLE ADC_SAMPLETIME_47CYCLES_5
#elif defined(STM32G4)
#define CH_A ADC_CHANNEL_1
#define CH_B ADC_CHANNEL_2
#define SAMPLE ADC_SAMPLETIME_47CYCLES_5
#elif defined(STM32H7)
#define CH_A ADC_CHANNEL_16
#define CH_B ADC_CHANNEL_17
#define SAMPLE ADC_SAMPLETIME_64CYCLES_5
#else
#define CH_A ADC_CHANNEL_0
#define CH_B ADC_CHANNEL_1
#if defined(STM32F1)
#define SAMPLE ADC_SAMPLETIME_55CYCLES_5
#elif defined(STM32G0) || defined(STM32C0)
#define SAMPLE ADC_SAMPLETIME_79CYCLES_5
#else
#define SAMPLE ADC_SAMPLETIME_56CYCLES
#endif
#endif

#ifndef ADC_SCAN_ENABLE
#define ADC_SCAN_ENABLE ENABLE
#define ADC_SCAN_DISABLE DISABLE
#endif
#ifndef ADC_REGULAR_RANK_1 /* F4, F7: plain numbers */
#define ADC_REGULAR_RANK_1 1
#define ADC_REGULAR_RANK_2 2
#endif

static int adc_setup(int scan) {
    ADC_ChannelConfTypeDef ch = {0};
    if (adc.Instance)
        HAL_ADC_DeInit(&adc);
    DMA_HandleTypeDef *d = adc.DMA_Handle;
    memset(&adc, 0, sizeof adc);
    adc.DMA_Handle = d;
    adc.Instance = ADC1;
#ifndef STM32H7
    adc.Init.DataAlign = ADC_DATAALIGN_RIGHT;
#endif
    adc.Init.ScanConvMode = scan ? ADC_SCAN_ENABLE : ADC_SCAN_DISABLE;
    adc.Init.ContinuousConvMode = scan ? ENABLE : DISABLE;
    adc.Init.NbrOfConversion = scan ? 2 : 1;
    adc.Init.ExternalTrigConv = ADC_SOFTWARE_START;
#ifndef STM32F1
    adc.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;
    adc.Init.Resolution = ADC_RESOLUTION_12B;
    adc.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
    adc.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
#ifdef STM32H7
    adc.Init.ConversionDataManagement = scan ? ADC_CONVERSIONDATA_DMA_CIRCULAR : ADC_CONVERSIONDATA_DR;
#else
    adc.Init.DMAContinuousRequests = scan ? ENABLE : DISABLE;
#endif
#if defined(STM32L4) || defined(STM32G4) || defined(STM32G0) || defined(STM32C0) || defined(STM32H7)
    adc.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
#endif
#if defined(STM32G0) || defined(STM32C0)
    adc.Init.SamplingTimeCommon1 = SAMPLE;
    adc.Init.SamplingTimeCommon2 = SAMPLE;
#endif
#endif
    if (HAL_ADC_Init(&adc) != HAL_OK)
        return 0;
    for (int i = 0; i < 1 + scan; i++) {
        ch.Channel = i ? CH_B : CH_A;
        ch.Rank = i ? ADC_REGULAR_RANK_2 : ADC_REGULAR_RANK_1;
#if defined(STM32G0) || defined(STM32C0)
        ch.SamplingTime = ADC_SAMPLINGTIME_COMMON_1;
#else
        ch.SamplingTime = SAMPLE;
#endif
#if defined(STM32L4) || defined(STM32G4) || defined(STM32H7)
        ch.SingleDiff = ADC_SINGLE_ENDED;
        ch.OffsetNumber = ADC_OFFSET_NONE;
#endif
        if (HAL_ADC_ConfigChannel(&adc, &ch) != HAL_OK)
            return 0;
    }
#if defined(STM32L4) || defined(STM32G4)
    return HAL_ADCEx_Calibration_Start(&adc, ADC_SINGLE_ENDED) == HAL_OK;
#elif defined(STM32H7)
    return HAL_ADCEx_Calibration_Start(&adc, ADC_CALIB_OFFSET, ADC_SINGLE_ENDED) == HAL_OK;
#elif defined(STM32F1) || defined(STM32G0) || defined(STM32C0)
    return HAL_ADCEx_Calibration_Start(&adc) == HAL_OK;
#else
    return 1;
#endif
}

static const char *adc_row(int how) {
    static char line[48];
    static volatile uint16_t ring[8];
    unsigned a = 0, b = 0;
    if (how == DMA) {
        dma(&rx, adc_rx, DMA_PERIPH_TO_MEMORY, DMA_PDATAALIGN_HALFWORD, DMA_MDATAALIGN_HALFWORD, DMA_CIRCULAR);
        __HAL_LINKDMA(&adc, DMA_Handle, rx);
    }
    if (!adc_setup(how == DMA))
        return "set-up refused";
    converted = 0;
    if (how == DMA) {
        if (HAL_ADC_Start_DMA(&adc, (uint32_t *)ring, 8) != HAL_OK)
            return "start refused";
        if (!WAIT(converted >= 3))
            return "never ends";
        HAL_ADC_Stop_DMA(&adc);
        a = ring[0];
        b = ring[1];
        for (int i = 2; i < 8; i += 2)
            if (ring[i] != a || ring[i + 1] != b)
                return "ranks mixed up";
        snprintf(line, sizeof line, "%u %u", a, b);
        return line;
    }
    if ((how == POLL ? HAL_ADC_Start(&adc) : HAL_ADC_Start_IT(&adc)) != HAL_OK)
        return "start refused";
    if (how == POLL ? HAL_ADC_PollForConversion(&adc, 100) != HAL_OK : !WAIT(converted))
        return "never ends";
    snprintf(line, sizeof line, "%lu", (unsigned long)HAL_ADC_GetValue(&adc));
    HAL_ADC_Stop(&adc);
    return line;
}

/* --- PWM: 1 kHz, 25 % at once; 50 % set from the pulse's interrupt; 10, 20, 30, 70 % one a period by DMA --- */
void HAL_TIM_PWM_PulseFinishedCallback(TIM_HandleTypeDef *h) {
    if (++pulses == 1 && TIM1->DIER & TIM_IT_CC1)
        __HAL_TIM_SET_COMPARE(h, TIM_CHANNEL_1, 500);
}

static const char *pwm_row(int how) {
    TIM_OC_InitTypeDef oc = {0};
    static uint16_t widths[4] = {100, 200, 300, 700};
    if (tim.Instance) {
        HAL_TIM_PWM_Stop_IT(&tim, TIM_CHANNEL_1);
        HAL_TIM_PWM_DeInit(&tim);
    }
    memset(&tim, 0, sizeof tim);
    tim.Instance = TIM1;
#if defined(STM32G0) || defined(STM32C0)
    tim.Init.Prescaler = timer_hz(HAL_RCC_GetPCLK1Freq()) / 1000000 - 1;
#else
    tim.Init.Prescaler = timer_hz(HAL_RCC_GetPCLK2Freq()) / 1000000 - 1;
#endif
    tim.Init.Period = 999;
    tim.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 250;
    if (how == DMA) {
        dma(&tx, tim_tx, DMA_MEMORY_TO_PERIPH, DMA_PDATAALIGN_HALFWORD, DMA_MDATAALIGN_HALFWORD, DMA_NORMAL);
        __HAL_LINKDMA(&tim, hdma[TIM_DMA_ID_CC1], tx);
    }
    if (HAL_TIM_PWM_Init(&tim) != HAL_OK || HAL_TIM_PWM_ConfigChannel(&tim, &oc, TIM_CHANNEL_1) != HAL_OK)
        return "set-up refused";
    pulses = 0;
    HAL_StatusTypeDef st = how == POLL ? HAL_TIM_PWM_Start(&tim, TIM_CHANNEL_1)
                           : how == IT ? HAL_TIM_PWM_Start_IT(&tim, TIM_CHANNEL_1)
                                       : HAL_TIM_PWM_Start_DMA(&tim, TIM_CHANNEL_1, (uint32_t *)widths, 4);
    if (st != HAL_OK)
        return "start refused";
    uint32_t t0 = HAL_GetTick();
    while (how != POLL && !pulses && HAL_GetTick() - t0 < 50) {
    }
    if (how != POLL && !pulses)
        return "never ends";
    if (how == DMA && HAL_GetTick() - t0 < 3)
        return "four periods at once";
    return NULL;
}

int main(void) {
    HAL_Init();
#if defined(STM32L4) || defined(STM32G0) || defined(STM32G4)
    __HAL_RCC_PWR_CLK_ENABLE(); /* in CubeMX's HAL_MspInit */
#endif
    clocks();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
#if defined(STM32F7) || defined(STM32H7)
    __HAL_RCC_GPIOD_CLK_ENABLE();
#endif
    UART_ON();
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_SPI1_CLK_ENABLE();
    __HAL_RCC_DMA1_CLK_ENABLE();
#if defined(STM32F4) || defined(STM32F7)
    __HAL_RCC_DMA2_CLK_ENABLE();
#endif
#if defined(STM32G4)
    __HAL_RCC_DMAMUX1_CLK_ENABLE();
#endif
#if defined(STM32G4) || defined(STM32H7)
    __HAL_RCC_ADC12_CLK_ENABLE();
#elif defined(STM32L4) || defined(STM32G0) || defined(STM32C0)
    __HAL_RCC_ADC_CLK_ENABLE();
#else
    __HAL_RCC_ADC1_CLK_ENABLE();
#endif
#ifdef STM32F1
    __HAL_RCC_AFIO_CLK_ENABLE();
    __HAL_RCC_ADC_CONFIG(RCC_ADCPCLK2_DIV6);
#endif
    pin(UART_PORT, UART_PIN, UART_AF);
    GPIO_InitTypeDef io = {0};
    io.Pin = UART_PIN << 1; /* RX beside TX on every one of them */
    io.Mode = GPIO_MODE_AF_PP;
    io.Pull = GPIO_PULLUP;
#ifdef STM32F1
    io.Mode = GPIO_MODE_INPUT;
#else
    io.Alternate = UART_AF;
#endif
    HAL_GPIO_Init(UART_PORT, &io);

    io = (GPIO_InitTypeDef){0};
    io.Mode = GPIO_MODE_AF_OD;
    io.Speed = GPIO_SPEED_FREQ_HIGH;
#ifdef STM32F1
    io.Pin = GPIO_PIN_6 | GPIO_PIN_7;
#else
    io.Pin = GPIO_PIN_8 | GPIO_PIN_9;
#if defined(STM32G0) || defined(STM32C0)
    io.Alternate = 6;
#else
    io.Alternate = 4;
#endif
#endif
    HAL_GPIO_Init(GPIOB, &io);
    __HAL_RCC_I2C1_CLK_ENABLE();

    io = (GPIO_InitTypeDef){0};
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
    io.Pin = GPIO_PIN_4;
    io.Mode = GPIO_MODE_OUTPUT_PP;
    io.Speed = GPIO_SPEED_FREQ_HIGH; /* on the F1 this is the output bit */
    HAL_GPIO_Init(GPIOA, &io);
#if defined(STM32G0) || defined(STM32C0)
#define SPI_AF 0
#else
#define SPI_AF 5
#endif
    pin(GPIOA, GPIO_PIN_5, SPI_AF);
    pin(GPIOA, GPIO_PIN_7, SPI_AF);
#ifdef STM32F1
    io.Pin = GPIO_PIN_6;
    io.Mode = GPIO_MODE_INPUT;
    HAL_GPIO_Init(GPIOA, &io);
#else
    pin(GPIOA, GPIO_PIN_6, SPI_AF);
#endif
    io = (GPIO_InitTypeDef){0};
    io.Pin = GPIO_PIN_0 | GPIO_PIN_1;
    io.Mode = GPIO_MODE_ANALOG;
    HAL_GPIO_Init(GPIOA, &io);
    pin(GPIOA, GPIO_PIN_8, TIM1_AF);

    uart.Instance = UART;
    uart.Init.BaudRate = 115200;
    uart.Init.WordLength = UART_WORDLENGTH_8B;
    uart.Init.StopBits = UART_STOPBITS_1;
    uart.Init.Parity = UART_PARITY_NONE;
    uart.Init.Mode = UART_MODE_TX_RX;
    if (HAL_UART_Init(&uart) != HAL_OK)
        stop();

    i2c.Instance = I2C1;
    i2c.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
#if defined(STM32F1) || defined(STM32F4)
    i2c.Init.ClockSpeed = 100000;
    i2c.Init.DutyCycle = I2C_DUTYCYCLE_2;
#else /* a count of at most 1/8 us; low and high 5 us each, data after 2 counts, set up 5 (TIMINGR in the reference manuals) */
    uint32_t pclk = HAL_RCC_GetPCLK1Freq(), presc = (pclk + 7999999) / 8000000, half = pclk / presc / 200000;
    i2c.Init.Timing = (presc - 1) << 28 | 4 << 20 | 2 << 16 | (half - 1) << 8 | (half - 1);
#endif
    if (HAL_I2C_Init(&i2c) != HAL_OK)
        stop();

    spi.Instance = SPI1;
    spi.Init.Mode = SPI_MODE_MASTER;
    spi.Init.Direction = SPI_DIRECTION_2LINES;
    spi.Init.DataSize = SPI_DATASIZE_8BIT;
    spi.Init.CLKPolarity = SPI_POLARITY_LOW;
    spi.Init.CLKPhase = SPI_PHASE_1EDGE;
    spi.Init.NSS = SPI_NSS_SOFT;
    spi.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_16;
    spi.Init.FirstBit = SPI_FIRSTBIT_MSB;
#ifdef STM32H7
    spi.Init.NSSPMode = SPI_NSS_PULSE_DISABLE;
    spi.Init.MasterKeepIOState = SPI_MASTER_KEEP_IO_STATE_ENABLE;
#endif
    if (HAL_SPI_Init(&spi) != HAL_OK)
        stop();
    interrupts();
    say("START\r\n");

    for (int how = POLL; how <= DMA; how++) {
        if (how == DMA) {
            byte_dma(&tx, i2c_tx, DMA_MEMORY_TO_PERIPH);
            byte_dma(&rx, i2c_rx, DMA_PERIPH_TO_MEMORY);
            __HAL_LINKDMA(&i2c, hdmatx, tx);
            __HAL_LINKDMA(&i2c, hdmarx, rx);
        }
        row("I2C", how, i2c_row(how));
    }
    for (int how = POLL; how <= DMA; how++) {
        if (how == DMA) {
            byte_dma(&tx, spi_tx, DMA_MEMORY_TO_PERIPH);
            byte_dma(&rx, spi_rx, DMA_PERIPH_TO_MEMORY);
            __HAL_LINKDMA(&spi, hdmatx, tx);
            __HAL_LINKDMA(&spi, hdmarx, rx);
        }
        row("SPI", how, spi_row(how));
    }
    for (int how = POLL; how <= DMA; how++) {
        if (how == DMA) {
            byte_dma(&tx, uart_tx, DMA_MEMORY_TO_PERIPH);
            byte_dma(&rx, uart_rx, DMA_PERIPH_TO_MEMORY);
            __HAL_LINKDMA(&uart, hdmatx, tx);
            __HAL_LINKDMA(&uart, hdmarx, rx);
        }
        row("UART", how, uart_row(how));
    }
    for (int how = POLL; how <= DMA; how++)
        row("ADC", how, adc_row(how));
    for (int how = POLL; how <= DMA; how++) {
        row("PWM", how, pwm_row(how));
        HAL_Delay(100); /* what the pin does now is looked at from outside */
        HAL_Delay(200);
    }
    say("END\r\n");
    stop();
}
