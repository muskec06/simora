# Phase 51 / 02 — SPI and ADC of the i.MX RT with DMA

**Goal:** Zephyr's SPI driver with DMA, which the EVK's device tree switches on, moves a part's bytes.

**To do**
- The requests of LPSPI1 to LPSPI4 (DER.TDDE, RDDE) and of the ADC reach the DMAMUX, as those of the LPUARTs do (renode.py `IMXRT_UART_DMA`, ImxrtEdma.cs).
- A pair with a flash chip or a display; a twin with the wrong source.

**Done when:** the pair passes and the 134 scenarios of the board still do.

**Out of scope:** I2C with DMA, minor loop offsets.
