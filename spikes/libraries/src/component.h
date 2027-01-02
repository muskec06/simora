// Simora phase 46/03f: one line per component, "LIB <name> <values>", which the scenario compares with what it set.
#pragma once
#include <stdbool.h>
#include <stdio.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// The same list as PINS["esp32c3"] in gen.py; P8 to P10 are the SPI pins.
enum { P0 = 7, P1 = 3, P2 = 2, P3 = 1, P4 = 0, P5 = 10, P6 = 8, P7 = 9, P8 = 4, P9 = 5, P10 = 6, SDA = P9, SCL = P10 };

// A line starts only when everything before it went well: LIB(name, call that returns an esp_err_t) { ... the values ... }
static inline bool went(const char *name, esp_err_t err) {
  if (err != ESP_OK) printf("LIB %s failed: %s\n", name, esp_err_to_name(err));
  return err == ESP_OK;
}
static inline void wait_ms(unsigned ms) { vTaskDelay(pdMS_TO_TICKS(ms) + 1); }
// The first error of a row of calls
#define FIRST(a, b) ({ esp_err_t e_ = (a); e_ == ESP_OK ? (b) : e_; })
