// Simora phase 46/03f: the RMT receiver: the open-drain 1-Wire bus of onewire_bus, then frames that come back on the very pin they go out on.
// Then a read bit, a register of 6 bits and an empty clock that are one byte on the wire only together, and a transaction that keeps the chip select.
#include <driver/rmt_rx.h>
#include <driver/rmt_tx.h>
#include <driver/spi_master.h>
#include <ds18b20.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include <onewire_bus.h>
#include <onewire_device.h>
#include <soc/soc_caps.h>
#include <stdio.h>
#include <stdlib.h>

#define ROOM 110
static rmt_symbol_word_t sent[ROOM], heard[ROOM], whole[ROOM];
static volatile int count;
static QueueHandle_t done;

static bool got(rmt_channel_handle_t channel, const rmt_rx_done_event_data_t *e, void *arg) {
  BaseType_t woken = pdFALSE;
  for (size_t i = 0; i < e->num_symbols && count < ROOM; i++) whole[count++] = e->received_symbols[i];
#if SOC_RMT_SUPPORT_RX_PINGPONG
  if (!e->flags.is_last) return false;
#endif
  int all = count;
  xQueueSendFromISR(done, &all, &woken);
  return woken;
}

// How many of the n symbols came back with another level or a time that is more than a tick off; the last one's second half is the silence.
static void frame(const char *name, rmt_channel_handle_t tx, rmt_channel_handle_t rx, int n, bool pieces) {
  rmt_encoder_handle_t copy;
  const rmt_copy_encoder_config_t plain = {};
  ESP_ERROR_CHECK(rmt_new_copy_encoder(&plain, &copy));
  const rmt_receive_config_t range = {.signal_range_min_ns = 1000, .signal_range_max_ns = 12000000,
#if SOC_RMT_SUPPORT_RX_PINGPONG
                                      .flags.en_partial_rx = pieces
#endif
  };
  const rmt_transmit_config_t once = {.flags.eot_level = 1};
  count = 0;
  ESP_ERROR_CHECK(rmt_receive(rx, heard, sizeof heard, &range));
  ESP_ERROR_CHECK(rmt_transmit(tx, copy, sent, n * sizeof sent[0], &once));
  int all = 0, off = 0;
  if (!xQueueReceive(done, &all, pdMS_TO_TICKS(200))) printf("%s nothing\n", name);
  for (int i = 0; i < all; i++) {
    off += whole[i].level0 != sent[i].level0 || abs(whole[i].duration0 - sent[i].duration0) > 1;
    if (i < all - 1) off += whole[i].level1 != sent[i].level1 || abs(whole[i].duration1 - sent[i].duration1) > 1;
  }
  printf("%s %d off %d\n", name, all, off);
  for (int i = 0; off && i < 3; i++) printf("  heard %d/%d %d/%d\n", whole[i].level0, whole[i].duration0, whole[i].level1, whole[i].duration1);
  rmt_del_encoder(copy);
}

static void card_reader(void) {
#if CONFIG_IDF_TARGET_ESP32
  const spi_bus_config_t lines = {.sclk_io_num = 18, .miso_io_num = 19, .mosi_io_num = 23, .quadwp_io_num = -1, .quadhd_io_num = -1};
  const int select = 21;
#else
  const spi_bus_config_t lines = {.sclk_io_num = 6, .miso_io_num = 2, .mosi_io_num = 7, .quadwp_io_num = -1, .quadhd_io_num = -1};
  const int select = 10;
#endif
  const spi_device_interface_config_t bits = {.command_bits = 1, .address_bits = 6, .dummy_bits = 1, .clock_speed_hz = 1000000, .spics_io_num = select, .queue_size = 1, .flags = SPI_DEVICE_HALFDUPLEX};
  const spi_device_interface_config_t bytes = {.clock_speed_hz = 1000000, .spics_io_num = select, .queue_size = 1};
  spi_device_handle_t reader;
  ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &lines, SPI_DMA_CH_AUTO));
  ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &bits, &reader));
  spi_transaction_t in_bits = {.cmd = 1, .addr = 0x37, .rxlength = 8, .flags = SPI_TRANS_USE_RXDATA};   // VersionReg of an MFRC522
  ESP_ERROR_CHECK(spi_device_transmit(reader, &in_bits));
  ESP_ERROR_CHECK(spi_bus_remove_device(reader));
  ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &bytes, &reader));
  spi_transaction_t ask = {.length = 8, .tx_data = {0x80 | 0x37 << 1}, .flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_CS_KEEP_ACTIVE}, hear = {.length = 8, .flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_USE_RXDATA};
  ESP_ERROR_CHECK(spi_device_acquire_bus(reader, portMAX_DELAY));
  ESP_ERROR_CHECK(spi_device_transmit(reader, &ask));
  ESP_ERROR_CHECK(spi_device_transmit(reader, &hear));
  spi_device_release_bus(reader);
  printf("READER %02x %02x\n", in_bits.rx_data[0], hear.rx_data[0]);
}

void app_main(void) {
  card_reader();
  onewire_bus_handle_t bus;
  onewire_device_iter_handle_t each;
  onewire_device_t next;
  ds18b20_device_handle_t probe = NULL;
  const onewire_bus_config_t wire = {.bus_gpio_num = 4, .flags.en_pull_up = true};
  const onewire_bus_rmt_config_t how = {.max_rx_bytes = 10};
  const ds18b20_config_t none = {};
  int found = 0;
  float t = 0;
  ESP_ERROR_CHECK(onewire_new_bus_rmt(&wire, &how, &bus));
  ESP_ERROR_CHECK(onewire_new_device_iter(bus, &each));
  while (onewire_device_iter_get_next(each, &next) == ESP_OK) found += ds18b20_new_device_from_enumeration(&next, &none, &probe) == ESP_OK;
  if (probe && ds18b20_trigger_temperature_conversion(probe) == ESP_OK) ds18b20_get_temperature(probe, &t);
  printf("WIRE %d %.2f\n", found, t);
  if (probe) ds18b20_del_device(probe);
  onewire_bus_del(bus);

  done = xQueueCreate(4, sizeof(int));
  rmt_channel_handle_t tx, rx;
  const rmt_rx_channel_config_t ear = {.gpio_num = 5, .clk_src = RMT_CLK_SRC_DEFAULT, .resolution_hz = 1000000, .mem_block_symbols = SOC_RMT_MEM_WORDS_PER_CHANNEL};
  const rmt_tx_channel_config_t mouth = {.gpio_num = 5, .clk_src = RMT_CLK_SRC_DEFAULT, .resolution_hz = 1000000, .mem_block_symbols = SOC_RMT_MEM_WORDS_PER_CHANNEL,
                                         .trans_queue_depth = 2, .flags.init_level = 1};
  const rmt_rx_event_callbacks_t call = {.on_recv_done = got};
  ESP_ERROR_CHECK(rmt_new_rx_channel(&ear, &rx));
  ESP_ERROR_CHECK(rmt_new_tx_channel(&mouth, &tx));
  ESP_ERROR_CHECK(rmt_rx_register_event_callbacks(rx, &call, NULL));
  ESP_ERROR_CHECK(rmt_enable(rx));
  ESP_ERROR_CHECK(rmt_enable(tx));
  sent[0] = (rmt_symbol_word_t){.level0 = 0, .duration0 = 9000, .level1 = 1, .duration1 = 4500};   // NEC: a start, address and command, a stop
  for (int i = 0; i < 32; i++) sent[i + 1] = (rmt_symbol_word_t){.level0 = 0, .duration0 = 560, .level1 = 1, .duration1 = 0x00FF30CFu >> i & 1 ? 1690 : 560};
  sent[33] = (rmt_symbol_word_t){.level0 = 0, .duration0 = 560, .level1 = 1, .duration1 = 1000};
  frame("REMOTE", tx, rx, 34, false);
#if SOC_RMT_SUPPORT_RX_PINGPONG
  for (int i = 0; i < 100; i++) sent[i] = (rmt_symbol_word_t){.level0 = 0, .duration0 = 50 + i, .level1 = 1, .duration1 = 300 - i};
  frame("LONG", tx, rx, 100, true);
#endif
}
