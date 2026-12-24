# Phase 11 / 02 — Counter, Encoder and AnalogStream on the nRF52840

**Goal:** the three classes that Verino's nRF52 backend lacks, and their twins in Simora.

**To do**
- Verino: Counter with GPIOTE, PPI and a TIMER in counter mode; Encoder with QDEC (nRF52840 PS, chapter QDEC); AnalogStream with SAADC,
  EasyDMA and a TIMER through PPI. Roles in tools/pins.py for the nRF52.
- Simora: PPI, the counter mode of TIMER, QDEC and SAADC's buffer mode where Renode lacks them.
- Remove the refusal in `check_engine`; docs/limits.md.

**Done when:** the feature matrix shows "yes" for the three on nrf52840_dk, twins fail.

**Out of scope:** two streams at once; low-power figures.
