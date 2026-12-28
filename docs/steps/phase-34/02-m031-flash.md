# Phase 34 / 02 — Settings in the M031's flash

**Goal:** a firmware that keeps settings in the data flash is tried with everything that goes wrong there: a page not erased, a store that forgot its enable bit, a power cut.

**To do**
- FMC (manual 6.4): read, erase, program (32 and 64 bits, multi-word), checksum, all-one, IDs, DFBA from CONFIG0/1; the enable bits (APUEN, LDUEN, CFGUEN, SPUEN) and the
  register lock; programming only turns ones into zeros. LDROM, SPROM and the user configuration are there.
- Time by the data sheet (8.7): 20 ms for a page, 60 us for a word, in which the CPU stands still; characters that come meanwhile overrun the UART's FIFO.
- `power: cycle`, `simora stress` and the flash wear report (20,000 cycles) work as on the STM32.
- CRC and HDIV units, small ones, while there.

**Done when:** Nuvoton's FMC_RW, FMC_CRC32, CRC and HDIV samples; a settings store of our own with a power cut between erase and write, and its twin.
