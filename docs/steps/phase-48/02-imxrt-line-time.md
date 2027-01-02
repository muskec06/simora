# Phase 48 / 02 — The i.MX RT's serial lines take their time

**Goal:** LPUART bytes take the time of their baud rate both ways, as on every other Renode board (phase 44).

**To do**
- LineTimes.cs for the LPUART: FIFO size, overrun, `baud` and `de` of the services; spikes/uart-time and the Modbus spike with twins on the EVK.
- `vr::sleep` and `vr::power` on the i.MX RT stay refused in words (T-029).

**Done when:** docs/limits.md names only the C5 and C6 as boards whose bytes take no time.

**Out of scope:** FlexPWM, FlexCAN and USB of the i.MX RT.
