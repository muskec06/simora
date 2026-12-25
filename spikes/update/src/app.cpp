// Simora phase 24/02 firmware: an update over the air that is interrupted. Version 1 asks for a new image every 3 s until it has one. The new
// version checks itself (the network came up, two seconds of work) and only then marks itself valid; until that the bootloader goes back
// to version 1 at the next restart. HANGS: the new version stops working before its check (the watchdog restarts it).
// MARKS_FIRST: it marks itself valid before the check, the usual mistake.
#include <verino.h>
#include <verino_net.h>
#include <verino_watchdog.h>

#include "esp_https_ota.h"
#include "esp_ota_ops.h"
#include "esp_system.h"

#ifndef APP_VERSION
#define APP_VERSION 1
#endif
#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif

namespace {
bool pending() {
  esp_ota_img_states_t state;
  return esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK && state == ESP_OTA_IMG_PENDING_VERIFY;
}
void keep() {
  if (!pending()) return;
  esp_ota_mark_app_valid_cancel_rollback();
  vr::log::info("UPDATE version %d kept", APP_VERSION);
}
bool update() {
  esp_http_client_config_t http = {};
  http.url = "http://10.0.2.100/fw.bin";
  http.timeout_ms = 3000;
  esp_https_ota_config_t ota = {};
  ota.http_config = &http;
  esp_https_ota_handle_t h = nullptr;
  esp_err_t e = esp_https_ota_begin(&ota, &h);
  for (int told = 0; e == ESP_OK && (e = esp_https_ota_perform(h)) == ESP_ERR_HTTPS_OTA_IN_PROGRESS; e = ESP_OK) {
    if (const int kb = esp_https_ota_get_image_len_read(h) / 1024; kb >= told + 100) vr::log::info("UPDATE %d KB", told = kb / 100 * 100);
  }
  if (e == ESP_OK && !esp_https_ota_is_complete_data_received(h)) e = ESP_ERR_INVALID_SIZE;
  if (e == ESP_OK) e = esp_https_ota_finish(h);
  else if (h) esp_https_ota_abort(h);
  if (e != ESP_OK) vr::log::warn("UPDATE refused: %s", esp_err_to_name(e));
  return e == ESP_OK;
}
}  // namespace

VR_APP() {
  vr::log::info("UPDATE version %d from %s after %s", APP_VERSION, esp_ota_get_running_partition()->label, vr::reset_name(vr::reset_reason()));
#ifdef MARKS_FIRST
  keep();
#endif
#ifdef HANGS
  vr::watchdog::begin(1000);
  for (;;) vr::delay_ms(10);   // never feeds it
#endif
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) != vr::Err::Ok) vr::log::error("UPDATE no network");
  else {
    vr::delay_ms(2000);
    keep();
  }
  vr::Every ask{3000};
  for (;;) {
    if (ask) {
      vr::log::info("WORKING %d", APP_VERSION);
      if (APP_VERSION == 1 && vr::net::up() && update()) {
        vr::log::info("UPDATE downloaded");
        vr::delay_ms(1000);
        esp_restart();
      }
    }
    vr::delay_ms(10);
  }
}
