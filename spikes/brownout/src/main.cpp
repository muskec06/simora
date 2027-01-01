// Simora phase 42/02: a heater on GPIO4 that comes on 300 ms after a start, so that a tired supply does not see it at once.
// GPIO5 high switches the brown-out detector off, as many a sketch does to be rid of the message (the twins).
#include <stdio.h>
#include "driver/gpio.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "soc/rtc_cntl_reg.h"
#include "soc/soc.h"

static const char* why() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "power-on";
    case ESP_RST_BROWNOUT: return "brown-out";
    case ESP_RST_SW: return "software";
    default: return "something else";
  }
}

static void app() {
  gpio_reset_pin(GPIO_NUM_5);
  gpio_set_direction(GPIO_NUM_5, GPIO_MODE_INPUT);
  gpio_set_pull_mode(GPIO_NUM_5, GPIO_PULLDOWN_ONLY);
  gpio_reset_pin(GPIO_NUM_4);
  gpio_set_direction(GPIO_NUM_4, GPIO_MODE_OUTPUT);
  printf("START after %s\n", why());
  vTaskDelay(pdMS_TO_TICKS(50));
  if (gpio_get_level(GPIO_NUM_5)) REG_WRITE(RTC_CNTL_BROWN_OUT_REG, 0);
  vTaskDelay(pdMS_TO_TICKS(250));
  gpio_set_level(GPIO_NUM_4, 1);
  for (int s = 1;; ++s) {
    printf("HEAT %d\n", s);
    vTaskDelay(pdMS_TO_TICKS(1000));
  }
}

#ifdef ARDUINO
#include <Arduino.h>
void setup() {
  Serial.begin(115200);
  app();
}
void loop() {}
#else
extern "C" void app_main() { app(); }
#endif
