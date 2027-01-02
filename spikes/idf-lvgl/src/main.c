// Simora phase 46/03f: LVGL as it is, through Espressif's port and its driver for an ILI9341.
#include "../../libraries/src/component.h"

#include <driver/spi_master.h>
#include <esp_lcd_ili9341.h>
#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lvgl_port.h>

void app_main(void) {
  const spi_bus_config_t bus = {.sclk_io_num = P8, .miso_io_num = P9, .mosi_io_num = P10, .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 240 * 20 * 2 + 8};
  ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
  esp_lcd_panel_io_handle_t io;
  esp_lcd_panel_handle_t panel;
  const esp_lcd_panel_io_spi_config_t lines = ILI9341_PANEL_IO_SPI_CONFIG(P0, P1, NULL, NULL);
  const esp_lcd_panel_dev_config_t how = {.reset_gpio_num = -1, .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_BGR, .bits_per_pixel = 16};
  const lvgl_port_cfg_t port = ESP_LVGL_PORT_INIT_CONFIG();
  if (went("lvgl", FIRST(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &lines, &io), esp_lcd_new_panel_ili9341(io, &how, &panel))) &&
      went("lvgl", FIRST(FIRST(esp_lcd_panel_reset(panel), FIRST(esp_lcd_panel_init(panel), esp_lcd_panel_disp_on_off(panel, true))), lvgl_port_init(&port)))) {
    const lvgl_port_display_cfg_t screen = {.io_handle = io, .panel_handle = panel, .buffer_size = 240 * 20, .hres = 240, .vres = 320, .color_format = LV_COLOR_FORMAT_RGB565,
                                            .rotation = {.mirror_x = true},   // these modules' glass runs from right to left
                                            .flags = {.buff_dma = true, .swap_bytes = true}};
    lv_display_t *display = lvgl_port_add_disp(&screen);
    if (went("lvgl", display ? ESP_OK : ESP_FAIL) && lvgl_port_lock(0)) {
      lv_obj_set_style_bg_color(lv_screen_active(), lv_color_black(), 0);
      lv_obj_t *box = lv_obj_create(lv_screen_active());
      lv_obj_remove_style_all(box);
      lv_obj_set_pos(box, 20, 20);
      lv_obj_set_size(box, 40, 40);
      lv_obj_set_style_bg_color(box, lv_color_white(), 0);
      lv_obj_set_style_bg_opa(box, LV_OPA_COVER, 0);
      lv_refr_now(display);
      lvgl_port_unlock();
      printf("LIB lvgl drawn\n");
    }
  }
  printf("LIB end\n");
}
