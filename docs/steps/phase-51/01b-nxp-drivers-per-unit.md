# Phase 51 / 01b — NXP's drivers against the other models of the i.MX RT

**Goal:** no unit of the i.MX RT is tested only by Verino's backend, which came from the same hand as the model (01 found a wrong command that both had).

**To do**
- spikes/nxp-sdk: fsl_lpspi (a flash chip), fsl_adc (a voltage), fsl_pwm (frequency and duty), fsl_flexcan (a frame both ways), fsl_gpt, fsl_wdog (a reset), fsl_snvs_hp/lp (the clock), fsl_lpi2c with a write, a refused address and a refused byte.
- Each has a check whose value comes from the scenario, and a twin. What fails is looked up in NXP's header or driver before the model or Verino's backend changes.
- Verino's other backends with hand-written numbers: list them (nRF52840, Nuvoton, SAM D21) and say for each which maker's code already ran against the model.

**Done when:** each unit has a pair, or docs/limits.md says why not.

**Out of scope:** USB, Ethernet, LCD, SD card, DMA (02).
