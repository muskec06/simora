// Simora phase 46/03f: the components of esp-idf-lib as they are, all on one I2C bus.
#include "../../libraries/src/component.h"

#include <ads111x.h>
#include <aht.h>
#include <bh1750.h>
#include <bmp280.h>
#include <ds3231.h>
#include <hd44780.h>
#include <ina219.h>
#include <mcp23x17.h>
#include <mcp4725.h>
#include <pca9685.h>
#include <pcf8574.h>
#include <scd4x.h>
#include <sht3x.h>
#include <sht4x.h>
#include <string.h>
#include <tca9548.h>

static i2c_dev_t lcd_port;
static esp_err_t to_lcd(const hd44780_t *lcd, uint8_t data) { return pcf8574_port_write(&lcd_port, data); }

static void air(void) {
  float t = 0, h = 0, p = 0;
  static bmp280_t bmp;
  bmp280_params_t params;
  bmp280_init_default_params(&params);
  if (went("bmp280", FIRST(bmp280_init_desc(&bmp, BMP280_I2C_ADDRESS_1, 0, SDA, SCL), bmp280_init(&bmp, &params)))) {
    wait_ms(100);
    if (went("bmp280", bmp280_read_float(&bmp, &t, &p, &h))) printf("LIB bmp280 %.1f %.0f\n", t, p / 100);
  }
  static sht3x_t sht3;
  if (went("sht3x", FIRST(FIRST(sht3x_init_desc(&sht3, SHT3X_I2C_ADDR_VDD, 0, SDA, SCL), sht3x_init(&sht3)), sht3x_measure(&sht3, &t, &h)))) printf("LIB sht3x %.1f %.1f\n", t, h);
  static sht4x_t sht4;
  if (went("sht4x", FIRST(FIRST(sht4x_init_desc(&sht4, 0, SDA, SCL), sht4x_init(&sht4)), sht4x_measure(&sht4, &t, &h)))) printf("LIB sht4x %.1f %.1f\n", t, h);
  static aht_t aht = {.mode = AHT_MODE_NORMAL, .type = AHT_TYPE_AHT20};
  if (went("aht20", FIRST(FIRST(aht_init_desc(&aht, AHT_I2C_ADDRESS_GND, 0, SDA, SCL), aht_init(&aht)), aht_get_data(&aht, &t, &h)))) printf("LIB aht20 %.1f %.1f\n", t, h);
  static i2c_dev_t light;
  if (went("bh1750", FIRST(bh1750_init_desc(&light, BH1750_ADDR_HI, 0, SDA, SCL), bh1750_setup(&light, BH1750_MODE_CONTINUOUS, BH1750_RES_HIGH)))) {
    uint16_t lux = 0;
    wait_ms(200);
    if (went("bh1750", bh1750_read(&light, &lux))) printf("LIB bh1750 %u\n", lux);
  }
  static i2c_dev_t scd;
  if (went("scd4x", FIRST(FIRST(scd4x_init_desc(&scd, 0, SDA, SCL), scd4x_stop_periodic_measurement(&scd)), scd4x_start_periodic_measurement(&scd)))) {
    uint16_t co2 = 0;
    bool ready = false;
    while (scd4x_get_data_ready_status(&scd, &ready) == ESP_OK && !ready) wait_ms(100);
    if (went("scd4x", scd4x_read_measurement(&scd, &co2, &t, &h))) printf("LIB scd4x %u %.1f %.1f\n", co2, t, h);
  }
}

static void numbers(void) {
  static ina219_t ina;
  if (went("ina219", FIRST(FIRST(ina219_init_desc(&ina, INA219_ADDR_GND_GND, 0, SDA, SCL), ina219_init(&ina)),
                           ina219_configure(&ina, INA219_BUS_RANGE_32V, INA219_GAIN_0_125, INA219_RES_12BIT_1S, INA219_RES_12BIT_1S, INA219_MODE_CONT_SHUNT_BUS))) &&
      went("ina219", ina219_calibrate(&ina, 0.1f))) {
    float volts = 0, shunt = 0, amps = 0;
    wait_ms(10);
    if (went("ina219", FIRST(FIRST(ina219_get_bus_voltage(&ina, &volts), ina219_get_shunt_voltage(&ina, &shunt)), ina219_get_current(&ina, &amps))))
      printf("LIB ina219 %.2f %.2f %.1f\n", volts, shunt * 1000, amps * 1000);
  }
  static i2c_dev_t ads;
  if (went("ads1115", FIRST(FIRST(ads111x_init_desc(&ads, ADS111X_ADDR_GND, 0, SDA, SCL), ads111x_set_mode(&ads, ADS111X_MODE_SINGLE_SHOT)), ads111x_set_gain(&ads, ADS111X_GAIN_4V096)))) {
    static const ads111x_mux_t from[] = {ADS111X_MUX_0_GND, ADS111X_MUX_3_GND, ADS111X_MUX_0_1};
    float volts[3] = {};
    esp_err_t err = ESP_OK;
    for (int n = 0; n < 3; n++) {
      int16_t raw = 0;
      err = FIRST(err, FIRST(ads111x_set_input_mux(&ads, from[n]), ads111x_start_conversion(&ads)));
      err = FIRST(err, FIRST(ads111x_wait_conversion(&ads, 100), ads111x_get_value(&ads, &raw)));
      volts[n] = ads111x_gain_values[ADS111X_GAIN_4V096] * raw / ADS111X_MAX_VALUE;
    }
    if (went("ads1115", err)) printf("LIB ads1115 %.3f %.3f %.3f\n", volts[0], volts[1], volts[2]);
  }
  static i2c_dev_t rtc;
  bool lost = false;
  struct tm now = {.tm_year = 128, .tm_mon = 1, .tm_mday = 28, .tm_hour = 23, .tm_min = 59, .tm_sec = 58, .tm_wday = 1};
  if (went("ds3231", FIRST(FIRST(ds3231_init_desc(&rtc, 0, SDA, SCL), ds3231_get_oscillator_stop_flag(&rtc, &lost)), ds3231_set_time(&rtc, &now)))) {
    float t = 0;
    wait_ms(3100);
    if (went("ds3231", FIRST(ds3231_get_time(&rtc, &now), ds3231_get_temp_float(&rtc, &t))))
      printf("LIB ds3231 %s %04d-%02d-%02d %02d:%02d:%02d %.2f\n", lost ? "lost" : "kept", now.tm_year + 1900, now.tm_mon + 1, now.tm_mday, now.tm_hour, now.tm_min, now.tm_sec, t);
  }
}

static void chips(void) {
  static mcp23x17_t mcp;
  if (went("mcp23017", mcp23x17_init_desc(&mcp, 0x20, 0, SDA, SCL))) {
    uint32_t a = 2, b = 2;
    if (went("mcp23017", FIRST(FIRST(mcp23x17_set_mode(&mcp, 0, MCP23X17_GPIO_OUTPUT), mcp23x17_set_level(&mcp, 0, 1)), FIRST(mcp23x17_get_level(&mcp, 8, &a), mcp23x17_get_level(&mcp, 9, &b)))))
      printf("LIB mcp23017 %lu %lu\n", a, b);
  }
  static i2c_dev_t pcf;
  uint8_t port = 0;
  if (went("pcf8574", FIRST(FIRST(pcf8574_init_desc(&pcf, 0x22, 0, SDA, SCL), pcf8574_port_write(&pcf, 0xFE)), pcf8574_port_read(&pcf, &port)))) printf("LIB pcf8574 %d %d\n", port >> 6 & 1, port >> 7);
  static i2c_dev_t mux, behind;
  if (went("tca9548a", FIRST(tca9548_init_desc(&mux, TCA9548_ADDR_0, 0, SDA, SCL), bh1750_init_desc(&behind, BH1750_ADDR_LO, 0, SDA, SCL)))) {   // a light sensor behind channel 3 only
    static const uint8_t channels[] = {BIT(2), BIT(3), 0};
    int there[3];
    for (int n = 0; n < 3; n++) there[n] = tca9548_set_channels(&mux, channels[n]) == ESP_OK ? i2c_dev_probe(&behind, I2C_DEV_WRITE) == ESP_OK : -1;
    printf("LIB tca9548a %d %d %d\n", there[0], there[1], there[2]);
  }
  static i2c_dev_t dac;
  if (went("mcp4725", FIRST(mcp4725_init_desc(&dac, MCP4725A0_I2C_ADDR0, 0, SDA, SCL), mcp4725_set_raw_output(&dac, 2048, false)))) printf("LIB mcp4725 set\n");
  static i2c_dev_t servos;
  if (went("pca9685", FIRST(FIRST(pca9685_init_desc(&servos, 0x42, 0, SDA, SCL), pca9685_init(&servos)), FIRST(pca9685_set_pwm_frequency(&servos, 50), pca9685_set_pwm_value(&servos, 4, 307))))) {
    uint16_t hz = 0;
    pca9685_get_pwm_frequency(&servos, &hz);
    printf("LIB pca9685 %u\n", hz);
  }
  hd44780_t lcd = {.write_cb = to_lcd, .font = HD44780_FONT_5X8, .lines = 2, .pins = {.rs = 0, .e = 2, .d4 = 4, .d5 = 5, .d6 = 6, .d7 = 7, .bl = 3}};
  if (went("lcd1602", FIRST(FIRST(pcf8574_init_desc(&lcd_port, 0x27, 0, SDA, SCL), hd44780_init(&lcd)), FIRST(hd44780_switch_backlight(&lcd, true), hd44780_puts(&lcd, "Hello, Simora!"))))) {
    hd44780_gotoxy(&lcd, 3, 1);
    hd44780_puts(&lcd, "line two");
    printf("LIB lcd1602 written\n");
  }
}

void app_main(void) {
  ESP_ERROR_CHECK(i2cdev_init());
  air();
  numbers();
  chips();
  printf("LIB end\n");
}
