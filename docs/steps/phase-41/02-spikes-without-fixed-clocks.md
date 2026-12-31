# Phase 41 / 02 — Simora's own scenarios without fixed clocks

About 700 scenario files under spikes/ fix `systick_hz` and `timer_hz`, as Verino's did until 40/03. Four of Verino's failing twins had the value of another board.

**To do** (simora)
- Take the keys out where the platform is generated; after 41/01 on the H743 and F767 too. One or two scenarios keep them on purpose, to test the keys, and say so.
- The check of a scenario tells when a key is given that the firmware's setup makes needless.

**Done when:** no scenario sets them without a reason beside it and a full run is green.
