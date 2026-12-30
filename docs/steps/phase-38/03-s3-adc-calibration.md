# Phase 38 / 03 — The ESP32-S3's ADC calibration

On the simulated S3 `adc_cali_create_scheme_curve_fitting()` answers ESP_ERR_NOT_SUPPORTED, because the eFuse has no calibration; every real S3 has it. Firmware that insists on it stops only in Simora.

**To do** (simora)
- Find how the C3 got its calibration in Simora and what ESP-IDF reads on the S3 (eFuse block version and the calibration words); give the S3's eFuse values that belong to the model's own
  straight line, from ESP-IDF's formula and not typed in by hand.
- Scenario with its twin: millivolts through ESP-IDF's calibration at all four attenuations; the twin has a chip without it.

**Done when:** `adc_cali` works on the S3, the pair is ok, docs/limits.md loses the sentence, all S3 pairs with an ADC stay ok.
