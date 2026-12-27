/* The buses through ESP-IDF's own drivers, without Verino, on the ESP32 family: what spikes/own-stm32/src/hal.c does through ST's HAL. A 24LC256 on I2C (0x50),
 * a W25Q32 on SPI2, the console on UART0 (8 characters when it asks), two ADC pins, a PWM. Prints a line "BUS HOW ok", or what went wrong; for the ADC what it read.
 * HOW: POLL the call waits, IT the driver tells from its interrupt, DMA through the DMA. */
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_continuous.h"
#include "esp_adc/adc_oneshot.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#if CONFIG_IDF_TARGET_ESP32
enum { SDA = 21, SCL = 22, SCK = 18, MOSI = 23, MISO = 19, CS = 5, VOLTS_A = 34, VOLTS_B = 35, WAVE = 25 };
#elif CONFIG_IDF_TARGET_ESP32S3
enum { SDA = 8, SCL = 9, SCK = 12, MOSI = 11, MISO = 13, CS = 10, VOLTS_A = 1, VOLTS_B = 2, WAVE = 21 };
#else /* C3, C5, C6 */
enum { SDA = 4, SCL = 5, SCK = 6, MOSI = 7, MISO = 2, CS = 10, VOLTS_A = 3, VOLTS_B = 1, WAVE = 0 };
#endif

enum { POLL, IT, DMA };
static const char *HOW[] = {"POLL", "IT", "DMA"};
static SemaphoreHandle_t done;

static const char *same(const uint8_t *want, const uint8_t *got, int n) {
    static char text[48];
    for (int i = 0; i < n; i++)
        if (want[i] != got[i]) {
            snprintf(text, sizeof text, "byte %d is %02x, not %02x", i, got[i], want[i]);
            return text;
        }
    return NULL;
}

static void row(const char *bus, int how, const char *wrong) { printf("%s %s %s\n", bus, HOW[how], wrong ? wrong : "ok"); }

#define TRY(call, what) \
    do { \
        esp_err_t err_ = (call); \
        if (err_ != ESP_OK) { \
            static char text_[64]; \
            snprintf(text_, sizeof text_, "%s: %s", what, esp_err_to_name(err_)); \
            return text_; \
        } \
    } while (0)

/* --- I2C: 16 bytes to a page of the EEPROM, asked until it answers again, read back --- */
static bool i2c_done(i2c_master_dev_handle_t dev, const i2c_master_event_data_t *event, void *arg) {
    BaseType_t woken = pdFALSE;
    if (event->event == I2C_EVENT_DONE)
        xSemaphoreGiveFromISR(done, &woken);
    return woken;
}

static const char *i2c_row(int how) {
    static uint8_t out[18], in[16];
    uint16_t at = 0x100 + how * 64;
    i2c_master_bus_handle_t bus;
    i2c_master_dev_handle_t dev;
    i2c_master_bus_config_t b = {.i2c_port = I2C_NUM_0, .sda_io_num = SDA, .scl_io_num = SCL, .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
                                 .trans_queue_depth = how == IT ? 4 : 0, .flags.enable_internal_pullup = true};
    i2c_device_config_t d = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x50, .scl_speed_hz = 400000};
    out[0] = at >> 8;
    out[1] = (uint8_t)at;
    for (int i = 0; i < 16; i++)
        out[2 + i] = (uint8_t)(how * 50 + i * 7 + 1);
    memset(in, 0, sizeof in);
    TRY(i2c_new_master_bus(&b, &bus), "bus");
    TRY(i2c_master_bus_add_device(bus, &d, &dev), "device");
    if (how == IT) {
        i2c_master_event_callbacks_t c = {.on_trans_done = i2c_done};
        TRY(i2c_master_register_event_callbacks(dev, &c, NULL), "callback");
    }
    TRY(i2c_master_transmit(dev, out, sizeof out, 100), "write");
    if (how == IT && xSemaphoreTake(done, pdMS_TO_TICKS(100)) != pdTRUE)
        return "write never ends";
    int tries = 0;
    if (how == IT)
        vTaskDelay(pdMS_TO_TICKS(20)); /* the driver does not probe on a bus with a queue */
    else
        while (i2c_master_probe(bus, 0x50, 100) != ESP_OK)
            if (++tries > 1000)
                return "no answer after the write";
    TRY(i2c_master_transmit_receive(dev, out, 2, in, sizeof in, 100), "read");
    if (how == IT && xSemaphoreTake(done, pdMS_TO_TICKS(100)) != pdTRUE)
        return "read never ends";
    TRY(i2c_master_bus_rm_device(dev), "remove");
    TRY(i2c_del_master_bus(bus), "delete");
    if (how == POLL && tries == 0)
        return "did not wait for the write";
    return same(out + 2, in, sizeof in);
}

/* --- SPI: identify the flash, program 32 bytes, read them back in one transfer both ways --- */
static const char *spi_both(spi_device_handle_t dev, int how, const uint8_t *out, uint8_t *in, size_t n) {
    spi_transaction_t t = {.length = n * 8, .tx_buffer = out, .rx_buffer = in}, *r;
    if (how == POLL) {
        TRY(spi_device_polling_transmit(dev, &t), "transfer");
    } else {
        TRY(spi_device_queue_trans(dev, &t, pdMS_TO_TICKS(100)), "queue");
        TRY(spi_device_get_trans_result(dev, &r, pdMS_TO_TICKS(100)), "result");
    }
    return NULL;
}

static const char *spi_row(int how) {
    WORD_ALIGNED_ATTR static uint8_t out[36], in[36];
    const char *wrong;
    spi_device_handle_t dev;
    spi_bus_config_t b = {.mosi_io_num = MOSI, .miso_io_num = MISO, .sclk_io_num = SCK, .quadwp_io_num = -1, .quadhd_io_num = -1};
    spi_device_interface_config_t d = {.clock_speed_hz = 10000000, .mode = 0, .spics_io_num = CS, .queue_size = 2};
    TRY(spi_bus_initialize(SPI2_HOST, &b, how == DMA ? SPI_DMA_CH_AUTO : SPI_DMA_DISABLED), "bus");
    TRY(spi_bus_add_device(SPI2_HOST, &d, &dev), "device");
    memset(out, 0, sizeof out);
    out[0] = 0x9F;
    if ((wrong = spi_both(dev, how, out, in, 4)))
        return wrong;
    if (in[1] != 0xEF || in[2] != 0x40 || in[3] != 0x16)
        return "other identity";
    out[0] = 0x06; /* write enable */
    if ((wrong = spi_both(dev, how, out, NULL, 1)))
        return wrong;
    out[0] = 0x02; /* program a page */
    out[1] = 0;
    out[2] = (uint8_t)(1 + how);
    for (unsigned i = 4; i < sizeof out; i++)
        out[i] = (uint8_t)(how * 40 + i * 5);
    if ((wrong = spi_both(dev, how, out, NULL, sizeof out)))
        return wrong;
    uint8_t want[32];
    memcpy(want, out + 4, sizeof want);
    memset(out, 0, sizeof out);
    out[0] = 0x05;
    do
        if ((wrong = spi_both(dev, how, out, in, 2)))
            return wrong;
    while (in[1] & 1);
    out[0] = 0x03;
    out[2] = (uint8_t)(1 + how);
    if ((wrong = spi_both(dev, how, out, in, sizeof out)))
        return wrong;
    TRY(spi_bus_remove_device(dev), "remove");
    TRY(spi_bus_free(SPI2_HOST), "free");
    return same(want, in + 4, sizeof want);
}

/* --- UART: 8 characters in and out again: a read that waits; the driver's events --- */
static const char *uart_row(int how) {
    char text[10] = {0};
    QueueHandle_t events = NULL;
    fflush(stdout);
    TRY(uart_driver_install(UART_NUM_0, 256, 256, how == IT ? 8 : 0, how == IT ? &events : NULL, 0), "driver");
    printf("UART %s?\n", HOW[how]);
    int got = 0;
    if (how == POLL)
        got = uart_read_bytes(UART_NUM_0, text, 8, pdMS_TO_TICKS(1000));
    else
        for (uart_event_t e; got < 8 && xQueueReceive(events, &e, pdMS_TO_TICKS(1000));)
            if (e.type == UART_DATA)
                got += uart_read_bytes(UART_NUM_0, text + got, 8 - got, 0);
    text[8] = '\n';
    if (got == 8)
        uart_write_bytes(UART_NUM_0, text, 9);
    TRY(uart_wait_tx_done(UART_NUM_0, pdMS_TO_TICKS(100)), "send");
    TRY(uart_driver_delete(UART_NUM_0), "delete");
    return got == 8 ? NULL : "nothing came";
}

/* --- ADC: one pin at a time, raw and in mV; both in turn through the DMA --- */
static bool adc_made(adc_cali_handle_t *cali) {
#if ADC_CALI_SCHEME_CURVE_FITTING_SUPPORTED
    adc_cali_curve_fitting_config_t c = {.unit_id = ADC_UNIT_1, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    return adc_cali_create_scheme_curve_fitting(&c, cali) == ESP_OK;
#else
    adc_cali_line_fitting_config_t c = {.unit_id = ADC_UNIT_1, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    return adc_cali_create_scheme_line_fitting(&c, cali) == ESP_OK;
#endif
}

static const char *adc_row(int how) {
    static char text[64];
    adc_unit_t unit;
    adc_channel_t a, b;
    TRY(adc_oneshot_io_to_channel(VOLTS_A, &unit, &a), "pin");
    TRY(adc_oneshot_io_to_channel(VOLTS_B, &unit, &b), "pin");
    adc_cali_handle_t cali = NULL;
    bool calibrated = adc_made(&cali);
    int raw[2] = {-1, -1}, mv[2] = {-1, -1};
    if (how == POLL) {
        adc_oneshot_unit_handle_t adc;
        adc_oneshot_unit_init_cfg_t u = {.unit_id = ADC_UNIT_1};
        adc_oneshot_chan_cfg_t c = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
        TRY(adc_oneshot_new_unit(&u, &adc), "unit");
        TRY(adc_oneshot_config_channel(adc, a, &c), "channel");
        TRY(adc_oneshot_config_channel(adc, b, &c), "channel");
        TRY(adc_oneshot_read(adc, a, &raw[0]), "read");
        TRY(adc_oneshot_read(adc, b, &raw[1]), "read");
        TRY(adc_oneshot_del_unit(adc), "delete");
    } else {
        adc_continuous_handle_t adc;
        adc_continuous_handle_cfg_t h = {.max_store_buf_size = 1024, .conv_frame_size = 256};
        adc_digi_pattern_config_t p[2] = {{.atten = ADC_ATTEN_DB_12, .channel = a, .unit = ADC_UNIT_1, .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH},
                                          {.atten = ADC_ATTEN_DB_12, .channel = b, .unit = ADC_UNIT_1, .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH}};
#if CONFIG_IDF_TARGET_ESP32
#define FORMAT ADC_DIGI_OUTPUT_FORMAT_TYPE1
#define OF(d) (d).type1
#else
#define FORMAT ADC_DIGI_OUTPUT_FORMAT_TYPE2
#define OF(d) (d).type2
#endif
        adc_continuous_config_t c = {.pattern_num = 2, .adc_pattern = p, .sample_freq_hz = 20000, .conv_mode = ADC_CONV_SINGLE_UNIT_1, .format = FORMAT};
        static uint8_t frame[256];
        uint32_t n = 0;
        TRY(adc_continuous_new_handle(&h, &adc), "handle");
        TRY(adc_continuous_config(adc, &c), "config");
        TRY(adc_continuous_start(adc), "start");
        TRY(adc_continuous_read(adc, frame, sizeof frame, &n, 200), "read");
        TRY(adc_continuous_stop(adc), "stop");
        TRY(adc_continuous_deinit(adc), "delete");
        for (uint32_t i = 0; i + SOC_ADC_DIGI_RESULT_BYTES <= n; i += SOC_ADC_DIGI_RESULT_BYTES) {
            const adc_digi_output_data_t *d = (const void *)&frame[i];
            if (OF(*d).channel == a)
                raw[0] = OF(*d).data;
            if (OF(*d).channel == b)
                raw[1] = OF(*d).data;
        }
    }
    if (calibrated)
        for (int i = 0; i < 2; i++)
            TRY(adc_cali_raw_to_voltage(cali, raw[i], &mv[i]), "calibration");
    snprintf(text, sizeof text, "%d %d raw, %d %d mV", raw[0], raw[1], mv[0], mv[1]);
    return text;
}

/* --- PWM: 1 kHz, 25 % set; faded to 70 % by the unit, whose interrupt ends it --- */
static bool faded(const ledc_cb_param_t *p, void *arg) {
    BaseType_t woken = pdFALSE;
    if (p->event == LEDC_FADE_END_EVT)
        xSemaphoreGiveFromISR(done, &woken);
    return woken;
}

static const char *pwm_row(int how) {
    if (how == POLL) {
        ledc_timer_config_t t = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT, .timer_num = LEDC_TIMER_0, .freq_hz = 1000, .clk_cfg = LEDC_AUTO_CLK};
        ledc_channel_config_t c = {.gpio_num = WAVE, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_0, .timer_sel = LEDC_TIMER_0, .duty = 0};
        TRY(ledc_timer_config(&t), "timer");
        TRY(ledc_channel_config(&c), "channel");
        TRY(ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 256), "duty");
        TRY(ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0), "update");
        return NULL;
    }
    ledc_cbs_t cbs = {.fade_cb = faded};
    TRY(ledc_fade_func_install(0), "fade");
    TRY(ledc_cb_register(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, &cbs, NULL), "callback");
    TickType_t t0 = xTaskGetTickCount();
    TRY(ledc_set_fade_with_time(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 717, 200), "set fade");
    TRY(ledc_fade_start(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, LEDC_FADE_NO_WAIT), "start fade");
    if (xSemaphoreTake(done, pdMS_TO_TICKS(1000)) != pdTRUE)
        return "never ends";
    int ms = pdTICKS_TO_MS(xTaskGetTickCount() - t0);
    return ms >= 150 && ms <= 260 ? NULL : "fades at another speed";
}

void app_main(void) {
    done = xSemaphoreCreateCounting(8, 0);
    printf("START\n");
    row("I2C", POLL, i2c_row(POLL));
    row("I2C", IT, i2c_row(IT));
    row("SPI", POLL, spi_row(POLL));
    row("SPI", IT, spi_row(IT));
    row("SPI", DMA, spi_row(DMA));
    row("UART", POLL, uart_row(POLL));
    row("UART", IT, uart_row(IT));
    row("ADC", POLL, adc_row(POLL));
    row("ADC", DMA, adc_row(DMA));
    for (int how = POLL; how <= IT; how++) {
        row("PWM", how, pwm_row(how));
        vTaskDelay(pdMS_TO_TICKS(400)); /* what the pin does now is looked at from outside */
    }
    printf("END\n");
}
