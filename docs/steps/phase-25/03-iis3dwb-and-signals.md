# Phase 25 / 03 — IIS3DWB and signals from a file

**Goal:** a vibration sensor that delivers a real signal at 26.7 kHz.

**To do**
- Model `iis3dwb` (SPI) from ST's data sheet and AN5444: identity, reset, range, axis choice, FIFO of 512 entries of 7 bytes with tag and counter, watermark, overrun flag, INT1,
  output rate from the virtual clock. Clock mode and rate as T-040.
- Inputs follow a file: `set: {part: {signal: file, rate_hz: n}}` (CSV or raw int16/float32, one or three columns) and a formula (`sine`, sum of tones, noise with a seed).
  Any model input may use it; the reading at a time is the sample at that time.
- Scenario pair on ESP32-S3: a tone of known height and frequency; expected height and count of samples from the formula. Twins: wrong tone; FIFO read too late (overrun).
- Measure wall time per virtual second at full rate and write it down.

**Done when:** both pairs behave, no sample is lost over 10 s of virtual time, `python -m simora models --markdown` has the part, docs/limits.md says what is missing.

**Out of scope:** a Verino driver, the workbench part, self-test and temperature of the sensor.
