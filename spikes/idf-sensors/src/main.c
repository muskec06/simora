// Simora phase 46/03f: Espressif's own components for I2C parts as they are, all on one bus.
#include "../../libraries/src/component.h"

#include <bh1750.h>
#include <esp_io_expander_tca95xx_16bit.h>
#include <i2c_bus.h>
#include <lis2dh12.h>
#include <max17048.h>
#include <mcp23017.h>
#include <sht3x.h>

void app_main(void) {
  const i2c_config_t conf = {.mode = I2C_MODE_MASTER, .sda_io_num = SDA, .scl_io_num = SCL, .sda_pullup_en = true, .scl_pullup_en = true, .master.clk_speed = 400000};
  i2c_bus_handle_t bus = i2c_bus_create(I2C_NUM_0, &conf);
  i2c_master_bus_handle_t idf_bus = i2c_bus_get_internal_bus_handle(bus);

  bh1750_handle_t light;
  if (went("bh1750", FIRST(FIRST(bh1750_create(idf_bus, BH1750_I2C_ADDRESS_DEFAULT, &light), bh1750_power_on(light)), bh1750_set_measure_mode(light, BH1750_ONETIME_1LX_RES)))) {
    float lux = 0;
    wait_ms(200);
    if (went("bh1750", bh1750_get_data(light, &lux))) printf("LIB bh1750 %.0f\n", lux);
  }
  sht3x_handle_t air = sht3x_create(bus, 0x44);
  if (went("sht3x", sht3x_set_measure_mode(air, SHT3x_PER_2_MEDIUM))) {
    float t = 0, h = 0;
    wait_ms(600);
    if (went("sht3x", sht3x_get_humiture(air, &t, &h))) printf("LIB sht3x %.1f %.1f\n", t, h);
  }
  max17048_handle_t gauge = max17048_create(bus, MAX17048_I2C_ADDR_DEFAULT);
  if (went("max17048", gauge ? ESP_OK : ESP_FAIL)) {
    float volts = 0, percent = 0;
    wait_ms(1100);   // the first state of charge comes after a second
    if (went("max17048", FIRST(max17048_get_cell_voltage(gauge, &volts), max17048_get_cell_percent(gauge, &percent)))) printf("LIB max17048 %.2f %.0f\n", volts, percent);
  }
  mcp23017_handle_t mcp = mcp23017_create(idf_bus, 0x20);
  if (went("mcp23017", mcp ? FIRST(mcp23017_set_io_dir(mcp, 0xFE, MCP23017_GPIOA), FIRST(mcp23017_set_io_dir(mcp, 0xFF, MCP23017_GPIOB), mcp23017_write_io(mcp, 1, MCP23017_GPIOA))) : ESP_FAIL)) {
    const uint8_t b = mcp23017_read_io(mcp, MCP23017_GPIOB);
    printf("LIB mcp23017 %d %d\n", b & 1, b >> 1 & 1);
  }
  esp_io_expander_handle_t tca;
  uint32_t level = 0;
  if (went("tca9555", FIRST(FIRST(esp_io_expander_new_i2c_tca95xx_16bit(idf_bus, 0x24, &tca), FIRST(esp_io_expander_set_dir(tca, IO_EXPANDER_PIN_NUM_0, IO_EXPANDER_OUTPUT), esp_io_expander_set_level(tca, IO_EXPANDER_PIN_NUM_0, 1))),
                            esp_io_expander_get_level(tca, IO_EXPANDER_PIN_NUM_14 | IO_EXPANDER_PIN_NUM_15, &level))))
    printf("LIB tca9555 %lu %lu\n", level >> 14 & 1, level >> 15 & 1);
  lis2dh12_handle_t moves = lis2dh12_create(bus, LIS2DH12_I2C_ADDRESS);
  lis2dh12_config_t set;
  if (went("lis2dh12", lis2dh12_get_config(moves, &set))) {
    set.temp_enable = LIS2DH12_TEMP_DISABLE;
    set.odr = LIS2DH12_ODR_100HZ;
    set.opt_mode = LIS2DH12_OPT_HIGH_RES;
    set.x_enable = set.y_enable = set.z_enable = LIS2DH12_ENABLE;
    set.bdu_status = LIS2DH12_ENABLE;
    set.fs = LIS2DH12_FS_2G;
    lis2dh12_acce_value_t a;
    if (went("lis2dh12", lis2dh12_set_config(moves, &set))) {
      wait_ms(50);
      if (went("lis2dh12", lis2dh12_get_acce(moves, &a))) printf("LIB lis2dh12 %.2f %.2f\n", a.acce_x, a.acce_z);
    }
  }
  printf("LIB end\n");
}
