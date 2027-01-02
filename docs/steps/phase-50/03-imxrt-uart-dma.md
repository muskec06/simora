# Phase 50 / 03 — The i.MX RT's UART with DMA

**Goal:** firmware that sends and receives through the eDMA on an LPUART runs as it is, with the line's time of 48/02.

**To do**
- The requests TDRE and RDRF of BAUD.TDMAE and RDMAE reach the DMAMUX; the FIFO's watermark decides when.
- Check CCM_CSCDR1's reset value against the reference manual (today from memory).
- A pair: a block sent by DMA takes the time of the formula; a twin with the wrong DMAMUX source.

**Done when:** the pair passes and the 130 scenarios of the board still do.

**Out of scope:** RTS and CTS, SPI and I2C with DMA.
