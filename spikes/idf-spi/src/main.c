// Simora phase 46/03f: components for parts on SPI as they are, and LittleFS in the chip's own flash.
#include "../../libraries/src/component.h"

#include <driver/rc522_spi.h>
#include <driver/spi_master.h>
#include <esp_event.h>
#include <esp_lcd_ili9341.h>
#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_touch_xpt2046.h>
#include <esp_littlefs.h>
#include <max31855.h>
#include <rc522.h>
#include <rc522_picc.h>
#include <string.h>

static void glass(void) {
  esp_lcd_panel_io_handle_t io;
  esp_lcd_panel_handle_t panel;
  const esp_lcd_panel_io_spi_config_t lines = ILI9341_PANEL_IO_SPI_CONFIG(P0, P1, NULL, NULL);
  const esp_lcd_panel_dev_config_t how = {.reset_gpio_num = -1, .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_BGR, .bits_per_pixel = 16};
  if (!went("ili9341", FIRST(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &lines, &io), esp_lcd_new_panel_ili9341(io, &how, &panel))) ||
      !went("ili9341", FIRST(esp_lcd_panel_reset(panel), FIRST(esp_lcd_panel_init(panel), FIRST(esp_lcd_panel_mirror(panel, true, false), esp_lcd_panel_disp_on_off(panel, true)))))) return;
  static uint16_t dots[240 * 20];
  for (int y = 0; y < 320; y += 20) esp_lcd_panel_draw_bitmap(panel, 0, y, 240, y + 20, dots);
  wait_ms(300);
  memset(dots, 0xFF, sizeof dots);
  if (went("ili9341", esp_lcd_panel_draw_bitmap(panel, 20, 20, 60, 60, dots))) printf("LIB ili9341 drawn\n");
  wait_ms(50);
}

static void finger(void) {
  esp_lcd_panel_io_handle_t io;
  esp_lcd_touch_handle_t touch;
  const esp_lcd_panel_io_spi_config_t lines = ESP_LCD_TOUCH_IO_SPI_XPT2046_CONFIG(P2);
  const esp_lcd_touch_config_t how = {.x_max = 240, .y_max = 320, .rst_gpio_num = -1, .int_gpio_num = -1};
  esp_lcd_touch_point_data_t at = {};
  uint8_t points = 0;
  if (went("xpt2046", FIRST(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &lines, &io), esp_lcd_touch_new_spi_xpt2046(io, &how, &touch))) &&
      went("xpt2046", FIRST(esp_lcd_touch_read_data(touch), esp_lcd_touch_get_data(touch, &at, &points, 1))) && went("xpt2046", points ? ESP_OK : ESP_ERR_NOT_FOUND))
    printf("LIB xpt2046 %u %u\n", at.x, at.y);
}

static volatile bool seen;
static void card(void *arg, esp_event_base_t base, int32_t id, void *data) {
  const rc522_picc_state_changed_event_t *event = data;
  if (event->picc->state != RC522_PICC_STATE_ACTIVE || seen) return;
  char number[3 * RC522_PICC_UID_SIZE_MAX] = "";
  for (int n = 0; n < event->picc->uid.length; n++) sprintf(number + 2 * n, "%02X", event->picc->uid.value[n]);
  printf("LIB rc522 %s\n", number);
  seen = true;
}

static void cards(void) {
  rc522_spi_config_t lines = {.host_id = SPI2_HOST, .dev_config.spics_io_num = P5, .rst_io_num = -1};
  rc522_driver_handle_t driver;
  rc522_handle_t scanner;
  if (!went("rc522", FIRST(rc522_spi_create(&lines, &driver), rc522_driver_install(driver)))) return;
  const rc522_config_t how = {.driver = driver};
  if (!went("rc522", FIRST(rc522_create(&how, &scanner), FIRST(rc522_register_events(scanner, RC522_EVENT_PICC_STATE_CHANGED, card, NULL), rc522_start(scanner))))) return;
  for (int n = 0; n < 50 && !seen; n++) wait_ms(100);
  if (!seen) printf("LIB rc522 failed: no card\n");
}

static void files(void) {
  const esp_vfs_littlefs_conf_t where = {.base_path = "/store", .partition_label = "storage", .format_if_mount_failed = true};
  if (!went("littlefs", esp_vfs_littlefs_register(&where))) return;
  uint8_t wrote[300], read[301];
  for (int n = 0; n < 300; n++) wrote[n] = n * 7;
  FILE *f = fopen("/store/log.bin", "wb");
  if (f) fwrite(wrote, 1, sizeof wrote, f), fclose(f);
  if (!went("littlefs", FIRST(esp_vfs_littlefs_unregister("storage"), esp_vfs_littlefs_register(&where)))) return;
  f = fopen("/store/log.bin", "rb");
  const size_t got = f ? fread(read, 1, sizeof read, f) : 0;
  if (f) fclose(f);
  printf("LIB littlefs %u %d\n", (unsigned)got, memcmp(wrote, read, sizeof wrote) != 0);
}

void app_main(void) {
  const spi_bus_config_t bus = {.sclk_io_num = P8, .miso_io_num = P9, .mosi_io_num = P10, .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 240 * 20 * 2 + 8};
  ESP_ERROR_CHECK(esp_event_loop_create_default());
  ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
  for (int n = 0; n < 2; n++) gpio_set_direction((int[]){P2, P5}[n], GPIO_MODE_OUTPUT), gpio_set_level((int[]){P2, P5}[n], 1);   // nobody else listens meanwhile
  gpio_set_direction(P6, GPIO_MODE_OUTPUT), gpio_set_level(P6, 1);
  glass();
  finger();
  max31855_t tc = {0};   // init_desc takes what the caller has filled in
  float hot = 0, cold = 0;
  bool scv, scg, oc;
  if (went("max31855", FIRST(max31855_init_desc(&tc, SPI2_HOST, 4000000, P6), max31855_get_temperature(&tc, &hot, &cold, &scv, &scg, &oc)))) printf("LIB max31855 %.2f %.2f\n", hot, cold);
  files();
  cards();
  printf("LIB end\n");
}
