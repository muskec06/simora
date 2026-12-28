# Phase 33 / 01a — The M031 on Renode

**Goal:** Nuvoton's own samples run unchanged on an M032SE3AE, and a firmware that forgets what the chip asks for fails as it would there.

**To do**
- `simora/engines/Numicro.cs`: SYS and CLK (write lock, clock tree, pin functions, resets), GPIO with interrupts and de-bounce, UART, TIMER, WDT. A unit without its clock or pin does not work and says why.
- `simora/numicro.py`: `platform: "numicro:M032SE3AE"`, memory from the part number, pin table from the package's header (NOTICE.md).
- spikes/nuvoton: samples fetched by commit, scenarios with twins; `simora check` refuses what has no unit yet.

**Out of scope:** `simora init`, pin scan, the clock in the report (01b); every other unit; power-down (it only idles).

**Done when:** the package's UART, GPIO, TIMER, WDT and PLL samples pass as they come and each twin fails.
