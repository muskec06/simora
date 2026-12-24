# Phase 11 — every Verino feature on every board (history)

| Step | State | Commit |
| --- | --- | --- |
| [01-counting-pins](../steps/phase-11/01-counting-pins.md) | done | 2e823eb |
| [02-nrf52840-counting](../steps/phase-11/02-nrf52840-counting.md) | done | 292308e |
| [03-espressif-gaps](../steps/phase-11/03-espressif-gaps.md) | done | cec7bdf |
| [04-sleep-and-settings](../steps/phase-11/04-sleep-and-settings.md) | done | e968511 |
| [04b-rt1064-settings](../steps/phase-11/04b-rt1064-settings.md) | done | 3a69922 |
| [05-gate](../steps/phase-11/05-gate.md) | done | 6472b06 |

### phase-11/01-counting-pins — done (2e823eb)
- What exists: the solver gives a fan's tachometer and an encoder pins that count (roles `counter`, `encoder_a`, `encoder_b`).

### phase-11/02-nrf52840-counting — done (292308e)
- What exists: PPI, TIMER shortcuts, QDEC and SAADC with EasyDMA for the nRF52840; Verino's Counter, Encoder and AnalogStream there.

### phase-11/03-espressif-gaps — done (cec7bdf)
- What exists: QEMU patch 0014 (ESP32-S3 sleep, the ESP32's ADC stream through I2S0). STM32 streams above 20 kHz: the ADC asks for DMA by
  a GPIO (`dma1@100`) instead of being polled every 50 us.

### phase-11/04-sleep-and-settings — done (e968511)
- What exists: RTC alarm A in Stm32G0Rtc.cs, sleep on the G4 and C0, settings on the F767 (Stm32Flash.cs layout "f7").
- Run: `python3 checks/verino_examples.py --slim stm32-sleep`

### phase-11/04b-rt1064-settings — done (3a69922)
- What exists: ImxrtFlexSpi.cs (FlexSPI2 with the chip's flash), `flash_image()` in renode.py: an RT1064 image that runs from flash runs.
- Found: Verino's flash link did not copy `CodeQuickAccess` functions to the ITCM; fixed in Verino's pre-script.
