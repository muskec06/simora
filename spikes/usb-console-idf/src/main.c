// Simora phase 45/01: the console of ESP-IDF on the USB serial unit, through its driver: what is typed comes back.
#include <stdio.h>
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

void app_main(void)
{
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&cfg));
    usb_serial_jtag_vfs_use_driver();
    ESP_LOGI("usb", "start, computer %s", usb_serial_jtag_is_connected() ? "there" : "not there");
    for (unsigned n = 0;; n++) {
        char line[40];
        const int got = usb_serial_jtag_read_bytes(line, sizeof(line) - 1, pdMS_TO_TICKS(500));
        line[got > 0 ? got : 0] = 0;
        if (got > 0) {
            printf("heard %d: %s\n", got, line);
        }
        printf("BEAT %u, computer %s\n", n, usb_serial_jtag_is_connected() ? "there" : "not there");
    }
}
