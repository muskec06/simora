# Network (Wi-Fi) on simulated ESP32 — evaluation, 2026-11-20

Verino projects on ESP32 mostly use Wi-Fi. This note says what of that a simulator can check, how, and
what stays for hardware.

## What exists

- **Espressif QEMU** emulates no Wi-Fi or Bluetooth radio. It emulates an OpenCores Ethernet MAC
  (`open_eth`) on the `esp32` and `esp32s3` machines. Firmware needs `CONFIG_ETH_USE_OPENETH` and
  `esp_eth_mac_new_openeth`; QEMU needs `-nic user,model=open_eth` (TCP/UDP behind a NAT, host reachable
  at 10.0.2.2, `hostfwd` for servers on the device). Espressif's toolchain docs describe exactly this.
- **Wokwi** emulates the Wi-Fi hardware far enough that unmodified `esp_wifi` / Arduino `WiFi` code
  connects to a virtual access point ("Wokwi-GUEST"); traffic leaves through its public gateway or a
  private gateway (paid) for the local network. This is one of its strongest features.
- **LabWired** treats the ESP32 Wi-Fi MAC/PHY as a closed blob it cannot emulate; it has notes on an
  ESP32-C3 Wi-Fi MAC bridge (reverse engineering).
- Emulating Espressif's Wi-Fi in QEMU means modelling the registers the closed Wi-Fi library drives:
  reverse engineering of the kind Wokwi did. Not realistic for Simora now.

## Measured here (spikes/net-esp32)

ESP-IDF 6.1 (PlatformIO, espressif32 8.0.0) with openeth and the generic PHY (6.1 keeps only
`esp_eth_phy_new_generic` in the framework) on Simora's QEMU:

- DHCP gives 10.0.2.15 at ~1 s after boot; an HTTP GET to a Python server on the host returns 200 and
  the body. Works host-paced and with `-icount shift=5`, and as a Simora scenario (`network: user` on the
  board): pass in 2 s wall.
- ESP-IDF logs "add mac address to filter not supported" for multicast: harmless (the emulated MAC has no
  filter; frames still arrive).
- Firmware size: 290 KB with Ethernet + lwIP + sockets.
- Timing over the NAT follows host time, so network scenarios are deterministic in content (what was sent
  and answered), not in exact timestamps.

## What a simulator can check for a Wi-Fi product

Everything above `esp_netif` is the same code on Wi-Fi and on Ethernet: lwIP sockets, DNS, HTTP client and
server, TLS, MQTT, OTA download, JSON handling, reconnect logic driven by "IP lost / IP got" events,
timeouts, retries. That is most of the code that goes wrong in IoT firmware.

Left for hardware (Verino's `hardware` level, the rig): radio behaviour (RSSI, roaming, association
failures with a real AP), provisioning (SoftAP, BLE, SmartConfig), ESP-NOW, Wi-Fi power save, coexistence
(Wi-Fi with BLE, Wi-Fi taking ADC2), RF calibration time at boot.

## Wi-Fi (ESP32 family on esp-emulator, 2026-12-25)

The ESP32-C5 and C6 run on esp-emulator anyway; a scenario of an ESP32, S3 or C3 asks for it with `engine: esp-emu, machine: esp32c3` and names
the firmware's product build. The emulator has the radio and an access point: the firmware's own, unchanged Wi-Fi driver scans, joins (WPA2 or WPA3) and gets its address
by DHCP. No simulation build is needed; a wrong name or password is refused as by a router.

```yaml
board: {engine: esp-emu, machine: esp32c6, network: user, wifi: {ssid: simora, password: simora-pass}}   # these are the defaults
services: {mqtt: {}, http: {routes: []}, sntp: {}, dns: {}}   # at 10.0.2.100, as with QEMU; the device is 10.0.2.2
```

- The emulator cannot map a guest address to a host port, so it runs in a network namespace of its own (`simora/engines/netns.py`): 10.0.2.100
  is an address of that namespace's loopback, and `NetNs` carries each connection to the service. Nothing else is reachable: no internet.
- It needs Linux with unprivileged user namespaces. Ubuntu 24.04 forbids them by default; as root, once:
  `sysctl -w kernel.apparmor_restrict_unprivileged_userns=0` (keep it with a file in /etc/sysctl.d).
- With a network the chip does not run ahead of the host's clock (the NAT answers in the host's time), as with QEMU.
- Bluetooth LE (`services: {ble: {}}`): the firmware's calls to the chip's controller library go to `simora/services/ble.py`; the product's own
  build runs, not NimBLE over a UART as on QEMU. The model is the same: no pairing, no scanning, one phone at a time.
- Both in one app: on every ESP32 board of the workbench. On QEMU (ESP32, S3, C3) the network is the emulated Ethernet, which takes any name and
  password; an app that must notice a wrong one needs esp-emulator: the C5 and C6, or a scenario with `engine: esp-emu` (spikes/ble-setup).
- Not possible: switching the access point off while the firmware runs (`link: down`; use a W5500 for that), signal strength, roaming,
  ESP-NOW, SmartConfig.

## Decision

- **T-012:** Simora simulates the network of an ESP32 through QEMU's Ethernet, not Wi-Fi. The firmware's
  Wi-Fi bring-up is the only part that differs; Verino hides it behind one call (`vr::net`, Verino
  D-050), so the application code under test is the code that ships.
- Scenarios get network services and stimuli (S1-09, S1-10): an HTTP stub and an MQTT broker run by the
  runner with expectations on what the device sent, port forwarding for servers on the device, and link
  down/up to test reconnect logic.
- STM32 (S2-08): wired Ethernet through a W5500 model on the SPI bridge. The chip's sockets are carried to
  the same services (TCP to http/mqtt, UDP to sntp/dns, plus DHCP that comes with the part), so one scenario
  style covers both families. Verino's `vr::net::Tcp`/`Udp` keep the application code the same.
- Workbench (S3-04e): an app that uses `vr::net` on an ESP board without a W5500 runs with QEMU's NAT and the session
  broker (OpenCores Ethernet; its driver is in every workbench build of these boards, `buildbase/sdkconfig.net`) at 10.0.2.100:1883; the "Wi-Fi MQTT (ESP)" example uses it. Other apps run without a network, so they
  keep QEMU's skipped idle time.
- Simora itself emulates no radio; where the engine has one it is used (T-039, the section above).

## LoRa

A board with an SX1262 (`model: sx1262`, `lines: {busy: ..., dio1: ...}`) gets its other end from `services.lora`: a node or gateway with fixed settings
(defaults: 868.1 MHz, SF7, 125 kHz, 4/5, private sync word). Point to point only, no LoRaWAN.

```yaml
services:
  lora: {frequency_hz: 868100000, sf: 7, bw_khz: 125}
steps:
  - expect: {lora: {data: '^T 21'}, within: 6s}              # the other end received it
  - send: {lora: {data: lamp on, rssi_dbm: -97, snr_db: -5}} # corrupt: true: with a wrong CRC
```

A packet lasts its time on air (the data sheet's formula) and arrives only when frequency, spreading factor, bandwidth, sync word and IQ polarity agree and the
receiver was listening before the preamble ended; otherwise the report and the step's hint say which setting differs. Example: spikes/lora (15 boards).
