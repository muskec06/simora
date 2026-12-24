# Phase 17 / 03b — The network over a W5500 comes back

**Goal:** a board with an Ethernet chip works again after a loose cable, without a restart.

**To do**
- Verino: `vr::net::begin` can be called again when no W5500 answered; a chip that lost its power is set up again (STM32 family and ESP32); a cable
  that was missing at power-up brings an address later.
- `simora stress` sees the network: MQTT messages of the device and the answer of its web server belong to the normal work.
- The three W5500 examples pass; checks/example_stress.py for all three engines, table docs/example-faults.md.

**Done when:** no crash, hang or missing recovery is left in the table.

**Out of scope:** Wi-Fi failures (the simulated ESP32 network has no radio).
