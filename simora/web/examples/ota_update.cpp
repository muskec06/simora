// Update over the air (ESP32, ESP32-C3, ESP32-S3): every 3 s version 1 asks the server for a new firmware. A new version checks itself (here: the
// network came up and 2 s of work) and only then marks itself valid; until that, the next restart brings the old version back.
// In the workbench: press Build & run, change VERSION to 2, then Offer in the Network panel; there you can also break the download.
// On hardware: https and your server's certificate in URL, a VERSION that the server is asked to compare, and VR_WIFI_SSID / VR_WIFI_PASSWORD.
#include <verino.h>
#include <verino_net.h>
#include "esp_https_ota.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "pins.h"

#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif

namespace {
constexpr int VERSION = 1;
constexpr char URL[] = "http://10.0.2.100/fw.bin";
vr::Pin lamp{pins::LAMP, vr::Output};

bool update() {
  esp_http_client_config_t http = {};
  http.url = URL;
  http.timeout_ms = 3000;
  esp_https_ota_config_t ota = {};
  ota.http_config = &http;
  const esp_err_t e = esp_https_ota(&ota);   // refuses an image that is not whole
  if (e != ESP_OK) vr::log::info("no update: %s", esp_err_to_name(e));
  return e == ESP_OK;
}

void keep_this_version() {
  esp_ota_img_states_t state;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) != ESP_OK || state != ESP_OTA_IMG_PENDING_VERIFY) return;
  esp_ota_mark_app_valid_cancel_rollback();
  vr::log::info("version %d works and stays", VERSION);
}
}  // namespace

VR_APP() {
  vr::log::info("version %d starts", VERSION);
  lamp.begin();
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) == vr::Err::Invalid) vr::log::fatal("NET no Wi-Fi name");
  vr::Every blink{VERSION == 1 ? 500u : 100u};
  vr::Every ask{3000};
  const uint32_t t0 = vr::millis();
  bool kept = false;
  for (;;) {
    if (blink) lamp.toggle();
    if (!kept && vr::net::up() && vr::millis() - t0 > 2000) {
      keep_this_version();
      kept = true;
    }
    if (ask && VERSION == 1 && vr::net::up() && update()) {
      vr::log::info("new version downloaded, restarting");
      vr::delay_ms(500);
      esp_restart();
    }
    vr::delay_ms(10);
  }
}
