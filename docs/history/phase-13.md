# Phase 13 — STM32H743 (history)

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [01-h743-core](../steps/phase-13/01-h743-core.md) | done | c45757a |
| [02-h743-buses](../steps/phase-13/02-h743-buses.md) | done | c45757a |
| [03-h743-analog-and-rest](../steps/phase-13/03-h743-analog-and-rest.md) | done | c45757a |
| [04-h743-workbench](../steps/phase-13/04-h743-workbench.md) | done | c45757a |
| [05-gate](../steps/phase-13/05-gate.md) | done | 2333f30 |

## Handoff notes

### phase-13/03-h743-analog-and-rest and 04-h743-workbench — done (c45757a)
- What exists: layout "h7" in Stm32Adc.cs, Stm32H7Pwr.cs, Renode's MCAN as `can1`, `nucleo_h743zi` in appboards.py; Verino eafacfc (settings, sleep, CAN).
- Measured on the board: 11 of 12 features (no RTOS, as on every stand-alone STM32), 23 of 23 part tasks, 58 of 58 pin checks.
- Found by the pin check: `keep_exti` skipped port B, whose block has an empty line in Renode's file.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md`, the same for docs/parts.md and docs/pins.md.
- Run: `python3 checks/feature_matrix.py --boards nucleo_h743zi`

### phase-13/01-h743-core and 02-h743-buses — done (c45757a)
- What exists: stm32h743.repl with `platform_copy()`, Stm32H7Rcc.cs, Stm32H7Spi.cs, the H7 in Stm32Iwdg.cs and Stm32F4Dma.cs, 29 spikes with twins (the F767 has 28).
- Found: Verino wrote SYSCFG before its clock was on (fixed there); Renode's H7 RCC loses the enable bits of units it does not model.
- Decision: 400 MHz (voltage scale 1), as any revision of the chip allows it.
