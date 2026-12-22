# Phase 4 / 01 — Driver evidence

**Goal:** `python3 checks/driver_evidence.py` passes, so `checks/ci.sh` gets past its second line.

**Now:** 14 drivers fail (2026-12-22):
- no `verino.sim[]` entry although `level` is `sim`: hc165, keypad, mcp23008, mcp23s17, pca9555, quectel, tca9548a, tm1637;
- the entry names the part of the scenario instead of its model (`room`, `probe`, `sonar`, `scale`, `tft`, `tof`): dht,
  ds18b20, hcsr04, hx711, tft, vl53l0x.

**To do**
- Find what writes `verino.sim[]` (Verino `tools/`, from report.json `models`) and why it stored part names; the
  report must carry model names. Fix the cause, then the data in `../verino-drivers/drivers/*/library.json`.
- quectel: `spikes/cellular` has scenarios with twins; add its entries from a run.
- The others have only `sim/run.json` checklists (`checks/hwcheck_sim.py`) or eval tasks. Either accept that kind of
  evidence in the checker (file named, twin required) or write a scenario pair. No entry without a run.
- verino-drivers README table lacks dht, ds18b20, hcsr04, lcd1602, mpu6050, tft, vl53l0x.

**Done when:** the check prints `ok`; a test with a part name instead of a model name still fails it.

**Out of scope:** new drivers, new models.
