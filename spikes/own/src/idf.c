// The app of spikes/own with ESP-IDF alone: a tick every 500 ms, a button that turns a LED over, and at the second press a restart that a counter in NVS survives.
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"

#define BUTTON GPIO_NUM_4
#define LED GPIO_NUM_5
static const char *TAG = "own";

static void tick(void *arg)
{
    for (int n = 1;; n++) {
        vTaskDelay(pdMS_TO_TICKS(500));
        ESP_LOGI(TAG, "TICK %d", n);
    }
}

void app_main(void)
{
    nvs_handle_t h;
    int32_t starts = 0;
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(nvs_open("own", NVS_READWRITE, &h));
    nvs_get_i32(h, "starts", &starts);
    ESP_ERROR_CHECK(nvs_set_i32(h, "starts", ++starts));
    ESP_ERROR_CHECK(nvs_commit(h));
    ESP_LOGI(TAG, "START %d", (int)starts);

    gpio_config_t in = {.pin_bit_mask = 1ULL << BUTTON, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config_t out = {.pin_bit_mask = 1ULL << LED, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&in);
    gpio_config(&out);
    xTaskCreate(tick, "tick", 3072, NULL, 5, NULL);
    for (int was = 1, presses = 0;;) {
        int now = gpio_get_level(BUTTON);
        if (was && !now) {
            gpio_set_level(LED, ++presses & 1);
            ESP_LOGI(TAG, "PRESSED %d", presses);
            if (presses == 2) esp_restart();
        }
        was = now;
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
