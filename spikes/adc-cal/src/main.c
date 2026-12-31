/* Channels 0 to 3 of both ADC units (GPIO1 to 4 and GPIO11 to 14), one attenuation each: 0, 2.5, 6 and 12 dB. One line a unit, in millivolts. */
#include <stdio.h>
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static void unit_row(adc_unit_t id) {
    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t u = {.unit_id = id};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&u, &adc));
    int mv[4];
    for (int at = 0; at < 4; at++) {
        adc_oneshot_chan_cfg_t c = {.atten = (adc_atten_t)at, .bitwidth = ADC_BITWIDTH_DEFAULT};
        adc_cali_curve_fitting_config_t k = {.unit_id = id, .chan = (adc_channel_t)at, .atten = (adc_atten_t)at, .bitwidth = ADC_BITWIDTH_DEFAULT};
        adc_cali_handle_t cali;
        ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, (adc_channel_t)at, &c));
        esp_err_t err = adc_cali_create_scheme_curve_fitting(&k, &cali);
        if (err != ESP_OK) {
            printf("ADC%d not calibrated: %s\n", id + 1, esp_err_to_name(err));
            adc_oneshot_del_unit(adc);
            return;
        }
        ESP_ERROR_CHECK(adc_oneshot_get_calibrated_result(adc, cali, (adc_channel_t)at, &mv[at]));
        adc_cali_delete_scheme_curve_fitting(cali);
    }
    adc_oneshot_del_unit(adc);
    printf("ADC%d %d %d %d %d mV\n", id + 1, mv[0], mv[1], mv[2], mv[3]);
}

void app_main(void) {
    for (;;) {
        unit_row(ADC_UNIT_1);
        unit_row(ADC_UNIT_2);
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}
