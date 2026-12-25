# Phase 21 / 01 — MAX31865 and ADS1220

**Goal:** industrial inputs: platinum temperature sensors and bridges.

**To do**
- Models models/max31865.py and models/ads1220.py from the data sheets, strict timing; tests against the data sheets' own tables.
- Drivers in verino-drivers with a native test and a mutation check; both set themselves up again after a loss of power.
- spikes/data-logger (with step 02) on every board, with twins; spikes/driver-faults; one workbench task for each.

**Done when:** `sim` on Xtensa, RISC-V, F4 and the other families, with failing twins.

**Out of scope:** excitation currents of the ADS1220, 3-wire lead compensation.
