// Simora phase 46/03f: components for parts on single pins as they are.
#include "../../libraries/src/component.h"

#include <button_gpio.h>
#include <dht.h>
#include <ds18b20.h>
#include <hx711.h>
#include <iot_button.h>
#include <iot_knob.h>
#include <led_strip.h>
#include <onewire_bus.h>
#include <ultrasonic.h>

static volatile bool down, up;
static void pressed(void *button, void *arg) { down = true; }
static void released(void *button, void *arg) { up = true; }

static void one_pin(void) {
  float t = 0, h = 0;
  wait_ms(1100);   // a DHT wants a second of supply
  if (went("dht22", dht_read_float_data(DHT_TYPE_AM2301, P5, &h, &t))) printf("LIB dht22 %.1f %.1f\n", t, h);
  if (went("dht11", dht_read_float_data(DHT_TYPE_DHT11, P6, &h, &t))) printf("LIB dht11 %.1f %.1f\n", t, h);
  hx711_t cell = {.dout = P9, .pd_sck = P8, .gain = HX711_GAIN_A_128};
  int32_t code = 0;
  if (went("hx711", FIRST(FIRST(hx711_init(&cell), hx711_wait(&cell, 1000)), hx711_read_data(&cell, &code)))) printf("LIB hx711 %ld\n", code);
  const ultrasonic_config_t sonar = {.group = {.trigger_gpio = P10}, .sensor = {.echo_gpio = P7, .temperature_compensation = true, .ambient_temperature_c = 20}};
  ultrasonic_sensor_t ears;
  ultrasonic_result_t echo;
  if (went("hcsr04", FIRST(ultrasonic_init(&sonar, &ears), ultrasonic_measure(ears, &echo)))) printf("LIB hcsr04 %.1f\n", echo.distance_m * 100);
}

static void wires(void) {
  const onewire_bus_config_t wire = {.bus_gpio_num = P4, .flags.en_pull_up = true};
  const onewire_bus_rmt_config_t rmt = {.max_rx_bytes = 10};
  onewire_bus_handle_t bus;
  onewire_device_iter_handle_t all;
  if (went("ds18b20", FIRST(onewire_new_bus_rmt(&wire, &rmt, &bus), onewire_new_device_iter(bus, &all)))) {
    int found = 0;
    float t = 0;
    onewire_device_t next;
    ds18b20_device_handle_t sensor = NULL;
    const ds18b20_config_t none = {};
    while (onewire_device_iter_get_next(all, &next) == ESP_OK) found += ds18b20_new_device_from_enumeration(&next, &none, &sensor) == ESP_OK;
    if (went("ds18b20", sensor ? FIRST(ds18b20_trigger_temperature_conversion(sensor), ds18b20_get_temperature(sensor, &t)) : ESP_ERR_NOT_FOUND)) printf("LIB ds18b20 %d %.2f\n", found, t);
  }
  const led_strip_config_t leds = {.strip_gpio_num = P3, .max_leds = 3, .led_model = LED_MODEL_WS2812, .color_component_format = LED_STRIP_COLOR_COMPONENT_FMT_GRB};
  const led_strip_rmt_config_t pace = {.resolution_hz = 10000000};
  led_strip_handle_t strip;
  if (went("led_strip", FIRST(led_strip_new_rmt_device(&leds, &pace, &strip), FIRST(led_strip_set_pixel(strip, 0, 255, 0, 0), led_strip_set_pixel(strip, 1, 0, 255, 0)))) &&
      went("led_strip", FIRST(led_strip_set_pixel(strip, 2, 0, 0, 255), led_strip_refresh(strip))))
    printf("LIB led_strip shown\n");
}

static void hands(void) {
  button_handle_t button;
  const button_config_t usual = {};
  const button_gpio_config_t pin = {.gpio_num = P0, .active_level = 0};
  if (went("button", FIRST(FIRST(iot_button_new_gpio_device(&usual, &pin, &button), iot_button_register_cb(button, BUTTON_PRESS_DOWN, NULL, pressed, NULL)),
                           iot_button_register_cb(button, BUTTON_PRESS_UP, NULL, released, NULL)))) {
    wait_ms(100);
    printf(down ? "pressed by nobody\n" : "ready\n");
    for (int i = 0; !down && i < 250; i++) wait_ms(10);   // nobody at all: go on after 5 s
    printf("down\n");
    for (int i = 0; !up && i < 250; i++) wait_ms(10);
    printf("LIB button %d %d\n", down, up);
  }
  const knob_config_t sides = {.default_direction = 0, .gpio_encoder_a = P1, .gpio_encoder_b = P2};
  knob_handle_t knob = iot_knob_create(&sides);
  if (went("knob", knob ? ESP_OK : ESP_FAIL)) {
    printf("turn\n");
    for (int i = 0; iot_knob_get_count_value(knob) < 2 && i < 250; i++) wait_ms(10);
    wait_ms(100);
    printf("LIB knob %d\n", iot_knob_get_count_value(knob));
  }
}

void app_main(void) {
  one_pin();
  wires();
  hands();
  printf("LIB end\n");
}
