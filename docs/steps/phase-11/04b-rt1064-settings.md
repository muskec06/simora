# Phase 11 / 04b — Settings on the i.MX RT1064

**Goal:** `vr::Settings` on the RT1064, or a reason why not.

**Seen:** the RT1064 has its flash (4 MB, a QSPI NOR die) behind FlexSPI2, and the firmware runs from it: the code that erases and programs must run
from RAM, with interrupts off. Renode maps the flash as plain memory at 0x70000000.

**To do**
- Verino: erase a 4 KB sector and program a page through FlexSPI2's IP commands from RAM; the store of the F1 and G0 (2 x 8 KB) at the flash's end.
- Simora: FlexSPI2 with its look-up table and IP commands (write enable, sector erase, page program, read status) on that memory.
- settings-stress on the RT1064, with its twin.

**Done when:** docs/features.md says "yes" for settings on the RT1064.

**Out of scope:** the ROM's flash functions, FlexSPI1, sleep.
