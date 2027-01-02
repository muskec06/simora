# Phase 50 — Old answers, the i.MX RT's DMA: steps and handoff notes

| Step | State | Commit |
| --- | --- | --- |
| [50/01-dht-old-value](../steps/phase-50/01-dht-old-value.md) | done | 7f6d2ef |
| [50/02-usci-refused-byte](../steps/phase-50/02-usci-refused-byte.md) | done | 6d2faf2 |
| [50/03-imxrt-uart-dma](../steps/phase-50/03-imxrt-uart-dma.md) | done | 18fe132 |
| [50/04-gate](../steps/phase-50/04-gate.md) | done | the commit of this line |

### phase-50/03 — done (18fe132)
- What exists: simora/engines/ImxrtEdma.cs (`SimoraImxrtEdma`, `SimoraImxrtDmaMux`), the LPUART's `TxAsk` and `RxAsk`, IMXRT_UART_DMA in renode.py; `SimoraImxrtAnalog` in ImxrtRegs.cs (PLL registers in place of Renode's flip-flops).
- spikes/uart-dma-imxrt: Zephyr's uart_tx() and uart_rx_enable() as they are; 96 bytes at 9600 baud: 97.92 ms until the DMA is done (the formula); twin with a wrong DMAMUX source, told in the hint.
- Found: Zephyr on the RT read a UART clock of 0 Hz and ran at 1.25 Mbaud.
- Next step will use: 50/04, the gate; connect further units with `<unit>: Ask -> dmamux@<source>`.
- Run: `python -m simora run spikes/uart-dma-imxrt/sim/scenario-mimxrt1064_evk.yaml`
- All 134 scenarios of the board ran again with the new models. Open: the reset value of CCM_CSCDR1 is from memory; requests of SPI, I2C and ADC.

### phase-50/01 and 02 — done (7f6d2ef and the commit of this line)
- What exists: models/dht.py `early` (the age of an answer that is not the value of now; in a failed step's hint and the report's `early_reads`), `told` with `timing: warn` over 10 s; spikes/dht-old on the ESP32-C3, C5 and the BlackPill.
- "room answered with what it measured 12.0 s before, not with the value of now: ... the second of two reads, 2 s apart, brings the value".
- Done ahead of 49/04, whose full run (53291312159, sha 5cda4e5) does not have it: a run of `gpio-dht dht-old idf-pins libraries` before main.
- 50/02: spikes/nuvoton refused.c (`refused`, `refused-blind`): the USCI ends a write with NACKIF where the part refuses a byte; Numicro.cs was right as it stood.
- Next step will use: 50/03, ImxrtLpuart.cs and the DMAMUX of the i.MX RT.
- Run: `python -m simora run spikes/dht-old/sim/scenario-esp32c3-fail.yaml`
