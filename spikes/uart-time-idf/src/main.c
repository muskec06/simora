// Simora phase 44/02. UART0 at 9600 baud with ESP-IDF's driver, 10 bits a byte: the FIFO takes 96 bytes at once, and they are on the line for 100 ms.
// Then it takes 600 bytes that come without a pause (625 ms). BROKEN is busy for two seconds and has room for 256: the driver stops reading, the FIFO of 128
// runs full, and the rest is lost, as on a chip.
#include <stdio.h>
#include <string.h>
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#ifdef BROKEN
#define ROOM 256
#else
#define ROOM 1024
#endif

static void say(const char *s) {
  uart_write_bytes(UART_NUM_0, s, strlen(s));
  uart_wait_tx_done(UART_NUM_0, portMAX_DELAY);
}

void app_main(void) {
  esp_log_level_set("*", ESP_LOG_NONE);
  const uart_config_t c = {.baud_rate = 9600, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1,
                           .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT};
  uart_wait_tx_done(UART_NUM_0, portMAX_DELAY);
  uart_driver_install(UART_NUM_0, ROOM, 0, 0, NULL, 0);
  uart_param_config(UART_NUM_0, &c);
  say("\n");
  char line[96], text[96];
  memset(line, '-', sizeof line);
  line[95] = '\n';
  const int64_t t0 = esp_timer_get_time();
  uart_write_bytes(UART_NUM_0, line, sizeof line);
  const int64_t room = esp_timer_get_time() - t0;
  uart_wait_tx_done(UART_NUM_0, portMAX_DELAY);
  const int64_t done = esp_timer_get_time() - t0;
  snprintf(text, sizeof text, "96 bytes: taken after %d ms, on the line for %d ms\n", (int)(room / 1000), (int)((done + 500) / 1000));
  say(text);
#ifdef BROKEN
  vTaskDelay(pdMS_TO_TICKS(2000));
#endif
  for (;;) {
    static uint8_t got[1024];
    int n = 0, k;
    while ((k = uart_read_bytes(UART_NUM_0, got + n, n < 1000 ? 16 : 0, n ? pdMS_TO_TICKS(100) : portMAX_DELAY)) > 0) n += k;
    int wrong = 0;
    for (int i = 0; i < n; ++i) wrong += got[i] != '0' + i % 10;
    snprintf(text, sizeof text, "heard %d bytes, %d of them wrong\n", n, wrong);
    say(text);
  }
}
