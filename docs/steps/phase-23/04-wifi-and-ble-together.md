# Phase 23 / 04 — Wi-Fi and Bluetooth LE in one app

**Goal:** a device that is set up over Bluetooth and then works over Wi-Fi, as products do.

**To do**
- One firmware with `vr::ble` and `vr::net`: network name and password over BLE, then MQTT; on the ESP32-C6, C3 and S3 (esp-emulator).
- Twin: a wrong password over BLE; the device says so over BLE and stays reachable.
- The workbench allows both in one app where the flash is large enough.

**Done when:** pairs on three chips, one evaluation task.

**Out of scope:** Espressif's own provisioning protocol, coexistence timing of the one radio.
