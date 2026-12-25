# Phase 22 / 01 — Wi-Fi and Bluetooth LE on the ESP32-C5 and C6

**Goal:** the product's own build joins an access point and talks to a phone.

**To do**
- `board: {network: user, wifi: {ssid, password}}` and `services.ble` on esp-emu boards; services at the usual addresses; servers on the device.
- Verino's network, web, OTA and BLE examples with twins on the C6; MQTT and BLE on the C5; a wrong password and a wrong network name.
- The workbench: `vr::net` and `vr::ble` on both boards, its examples offered there.

**Done when:** the pairs behave, here and in CI; docs/network.md says what is not possible.

**Out of scope:** ESP-NOW, enterprise Wi-Fi, net and BLE in one workbench app.
