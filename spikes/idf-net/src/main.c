// Simora phase 46/03f: Espressif's MQTT client as it is, over its driver for a W5500.
#include "../../libraries/src/component.h"

#include <driver/spi_master.h>
#include <esp_eth.h>
#include <esp_eth_mac_w5500.h>
#include <esp_eth_phy_w5500.h>
#include <esp_event.h>
#include <esp_netif.h>
#include <mqtt_client.h>

static volatile bool online, heard;
static void address(void *arg, esp_event_base_t base, int32_t id, void *data) { online = true; }

static void mail(void *arg, esp_event_base_t base, int32_t id, void *data) {
  const esp_mqtt_event_handle_t event = data;
  if (id == MQTT_EVENT_CONNECTED) {
    esp_mqtt_client_subscribe(event->client, "cmd/one", 1);
  } else if (id == MQTT_EVENT_SUBSCRIBED) {
    esp_mqtt_client_publish(event->client, "tele/one", "hello", 0, 1, 0);
    printf("one listens\n");
  } else if (id == MQTT_EVENT_DATA) {
    printf("LIB mqtt 1 %.*s\n", event->data_len, event->data);
    heard = true;
  }
}

void app_main(void) {
  ESP_ERROR_CHECK(esp_event_loop_create_default());
  ESP_ERROR_CHECK(esp_netif_init());
  const spi_bus_config_t bus = {.sclk_io_num = P8, .miso_io_num = P9, .mosi_io_num = P10, .quadwp_io_num = -1, .quadhd_io_num = -1};
  ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
  spi_device_interface_config_t chip = {.mode = 0, .clock_speed_hz = 20000000, .queue_size = 20, .spics_io_num = P0};
  eth_w5500_config_t how = ETH_W5500_DEFAULT_CONFIG(SPI2_HOST, &chip);
  how.base.int_gpio_num = -1;   // no interrupt line: it asks every 10 ms
  how.base.poll_period_ms = 10;
  const eth_mac_config_t mac = ETH_MAC_DEFAULT_CONFIG();
  eth_phy_config_t phy = ETH_PHY_DEFAULT_CONFIG();
  phy.reset_gpio_num = -1;
  const esp_eth_config_t both = ETH_DEFAULT_CONFIG(esp_eth_mac_new_w5500(&how, &mac), esp_eth_phy_new_w5500(&phy));
  esp_eth_handle_t eth;
  uint8_t own[6] = {0x02, 0, 0, 0, 0, 1};
  const esp_netif_config_t usual = ESP_NETIF_DEFAULT_ETH();
  if (went("mqtt", FIRST(esp_eth_driver_install(&both, &eth), esp_eth_ioctl(eth, ETH_CMD_S_MAC_ADDR, own))) &&
      went("mqtt", FIRST(FIRST(esp_netif_attach(esp_netif_new(&usual), esp_eth_new_netif_glue(eth)), esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, address, NULL)), esp_eth_start(eth)))) {
    while (!online) wait_ms(10);
    const esp_mqtt_client_config_t broker = {.broker.address.uri = "mqtt://10.0.2.100:1883"};
    esp_mqtt_client_handle_t client = esp_mqtt_client_init(&broker);
    if (went("mqtt", FIRST(esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, mail, NULL), esp_mqtt_client_start(client))))
      while (!heard) wait_ms(10);
  }
  printf("LIB end\n");
}
