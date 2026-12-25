# Phase 21 / 02 — W25Q flash and MAX17048 fuel gauge

**Goal:** a place for data and the state of the battery: what every logger without mains power needs.

**To do**
- Driver w25q (pages, sectors, blocks, busy polling); the model gets the data sheet's erase and program times (strict).
- Model and driver max17048: hibernate mode, alerts, voltage reset. The state of charge is an input: Maxim's algorithm is not public.
- With step 01 in spikes/data-logger, spikes/driver-faults and the workbench tasks.

**Done when:** as in 01; firmware that does not wait for BUSY fails in the simulator.

**Out of scope:** file systems, quad SPI.
