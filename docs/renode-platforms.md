# Renode platforms: other STM32 chips and other Arm vendors (research, 2026-11-21)

Question: can Simora add STM32 chips beyond the F411/F446 parametrically, and does the same hold for Arm
microcontrollers of other vendors? Sources: the local Renode 1.17.0 portable install (platform files and the
model classes in `Infrastructure.dll`), stm32-data chip files, Antmicro's dts2repl.

## What Renode 1.17 ships

STM32 platform files (`platforms/cpus`): f0, f042, f072, f103, f4, f412, f429, f746, f777, g0, h7, h743, h747,
h753, l071, l072, l151, l552, w108, wba52. Their quality varies a lot:

| File | UART | GPIO | I2C | SPI | Timers | RCC | CAN | IWDG | Notes |
|---|---|---|---|---|---|---|---|---|---|
| stm32f4 (Simora's F411/F446 base) | STM32_UART | STM32_GPIOPort | STM32F1_I2C | STM32SPI | STM32_Timer | STM32F4_RCC | STMCAN | yes (Simora adds reset flags) | Ethernet, DMA, flash ctrl |
| stm32f103 | STM32_UART | STM32F1GPIOPort + AFIO | STM32F1_I2C | none | STM32_Timer | none | none | none | flash at 0x0 only |
| stm32g0 | STM32F7_USART | STM32_GPIOPort | STM32F7_I2C | STM32SPI | STM32_Timer | Python stub | STMCAN at the FDCAN address (wrong class) | STM32_IndependentWatchdog | ADC, DMA |
| stm32l071 / l552 / wba52 / h743 | yes | yes | yes | yes | yes | L0 / L5 / WBA / H7 RCC models | L5: yes | varies | |

Model classes available for building more platforms include STM32_UART, STM32F7_USART, STM32_GPIOPort,
STM32F1GPIOPort, STM32F1AFIO, STM32F1_I2C (the I2C v1 of F1/F4), STM32F7_I2C, STM32SPI, STM32H7_SPI, STM32_Timer, STMCAN,
STM32_FDCAN, STM32_IndependentWatchdog, STM32_ADC / G0 / F0 / F3 / H7 / L5 ADCs, STM32F0/F4/H7/L0/L5/WBA RCC,
STM32F0/F4/H7/L0 flash controllers, STM32DMA / G0 DMA / DMAMUX, STM32F4_RTC, STM32_RNG, STM32_CRC, STM_USB,
SDMMC, LTDC, QuadSPI.

## STM32: parametric generation is feasible

stm32-data (the Embassy project's machine-readable data, one JSON file per chip, ~1400 chips) lists every
peripheral with its base address, register block kind and IP version (`usart v2`, `i2c v1`, `spi v2_i2s`,
`gpio v2`, `can bxcan`, `rcc f4`...) and its interrupt numbers. Renode's models map onto IP versions, not
chips, so a generator can emit a `.repl` per chip:

- usart v1 → STM32_UART; usart v2+/lpuart → STM32F7_USART
- gpio v1 (F1) → STM32F1GPIOPort + STM32F1AFIO; gpio v2 → STM32_GPIOPort
- i2c v1 → STM32F1_I2C (F1, F2, F4); i2c v2 → STM32F7_I2C (Simora: SimoraStm32I2cV2, engines/Stm32I2cV2.cs)
- spi v1/v2/v3 → STM32SPI; spi v4+ (H7, U5) → STM32H7_SPI
- timer → STM32_Timer; iwdg → STM32_IndependentWatchdog; bxcan → STMCAN; fdcan → STM32_FDCAN
- rcc → the family's model where one exists (F0, F4, H7, L0, L5, WBA); otherwise a register stub that keeps
  writes and reports oscillators and PLLs ready (Simora already does this kind of model in C#)
- anything else → `Tag` or `sysbus ApplySVD` (named registers, reset values, logged accesses)

Gaps that need Simora work per family: RCC for F1, F2, F3, G4, L4, U5; the F1 SPI is missing from
stm32f103.repl (STM32SPI should fit the F1's SPI v1); G0's FDCAN needs the STM32_FDCAN class; ADC and DMA vary.
Verino needs per family its alternate-function table (tools/update_stm32_af.py already generates them from
the same data), the clock tree, and for F1 the older GPIO/AFIO register model.

## Other Arm vendors

Renode has platform files and peripheral models for several families:

- Nordic nRF52840: UART(E), SPI, TWI (I2C), GPIO + GPIOTE, RTC, timers, watchdog, PPI, radio (BLE/802.15.4).
  The best-covered non-ST family. Missing: I2C with DMA, SAADC, PWM and more, measured in docs/nrf52840.md.
- Renesas RA2E1, RA2L1, RA4M1 (Arduino Uno R4), RA6M5, RA8M1: GPIO, SCI, IIC, AGT, GPT, ICU.
- NXP: i.MX RT1064, RT500, RT700 (GPIO, LPSPI, ADC, FlexSPI, PWM), Kinetis K6x (UART, Ethernet), S32K118 /
  S32K388 (LPUART, LPI2C, timers, FlexIO, Ethernet).
- Microchip/Atmel: SAM4S (PIO, TWI, SPI, USART, ADC, DAC, watchdog), SAMD21/SAMD51 (UART, GPIO, I2C, RTC,
  timer), SAM E70.
- Silicon Labs EFR32/EFM32 series 1 and 2, Analog Devices/Maxim MAX32650 family, Nuvoton NPCX9, TI CC2538,
  Ambiq Apollo4.
- Not in Renode: Raspberry Pi RP2040/RP2350 (a community model set exists: matgla/Renode_RP2040, with a C++
  PIO simulator), GigaDevice GD32 (its F1 parts are register-compatible with STM32F1 models), Infineon XMC,
  Artery AT32.

For these, the parametric route is Antmicro's dts2repl: it converts a Zephyr devicetree into a `.repl` by
matching compatible strings to Renode models, and drives Antmicro's Renode Zephyr dashboard (several hundred
boards). Zephyr has devicetrees for nearly every Arm MCU, so a board gets a platform file wherever Renode has
the models; the result is as good as the model coverage of that family.

## Conclusion for Simora

- STM32: yes, parametric. A generator from stm32-data (plus a small mapping table and RCC stubs) can cover
  most of the line; each new family still needs its RCC stub, a check run with a Verino example, and Verino's
  own family support.
- Other vendors: yes where Renode has the models (nRF52, Renesas RA, NXP RT/S32K, SAM, EFR32). dts2repl gives
  the platform file; Verino would need a backend per vendor, which is the larger cost.
- Suggested order: F103 and G0 (Renode files exist; fill SPI/RCC/FDCAN gaps), then a stm32-data generator,
  then nRF52840 if Verino grows a Nordic backend.
- Update (S2-20): G071 done. stm32g0.repl needed a real RCC model (Stm32G0Rcc.cs), the IWDG reset flags at the
  G0 offsets and its EXTI links kept on pins that also feed timers; see docs/history/phase-2.md.
- Update (S2-21): F103 done. stm32f103.repl needed an RCC model, the IWDG, SPI units, a FLASH_ACR that reads back
  and the bit-band aliases, and its SVD download removed. F1's remapped pins (no AF numbers) are handled in
  Verino's generator and backend, not in Renode.
- Update (S2-22): the generator exists (`simora/stm32gen.py`, `platform: stm32:<CHIP>`), with rules for F1, F4
  and G0; all STM32 scenarios run on its output, and STM32F401RE was added from its data file alone. A new
  family needs its rule set (RCC model, SPI series, reset values, start-up pieces) and a check run; a new chip of
  a supported family needs only `python -m simora.stm32gen --import <chip>.json`.
- Update (S2-23): STM32L4 added as a family (new RCC model, the rest from existing Renode models).
- Update (S2-24): F1, G0 and L4 DMA through Simora's channel DMA model in place of Renode's STM32G0DMA /
  STM32LDMA (which move a block at once, ahead of the peripheral).
