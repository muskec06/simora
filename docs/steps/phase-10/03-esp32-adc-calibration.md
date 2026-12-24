# Phase 10 / 03 — ESP32 millivolts

**Goal:** `read_mv()` on the ESP32 gives the voltage on the pin, as on the C3.

**Seen:** the simulated ESP32 has blank eFuses. Verino then uses the nominal 0..3100 mV range over a model with 0..3900 mV, so 1.65 V reads 1311 mV.
Real chips have a Vref in eFuse, and ESP-IDF's line fitting uses it.

**To do**
- A Vref in the simulated eFuse (BLK0 ADC_VREF, 1100 mV) and the ADC model's curve as the inverse of ESP-IDF's published line for it, so that the
  offset near 0 V and the end of the range show as on the chip. The S3 in the same way if the matrix shows a difference.
- Scenarios and twins that hold the old numbers get the new ones from the formula.

**Done when:** the ADC row of the ESP32 passes within 2 %, and the end of the range is where the formula puts it.

**Out of scope:** noise and part-to-part spread.
