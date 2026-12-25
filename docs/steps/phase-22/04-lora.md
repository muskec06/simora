# Phase 22 / 04 — LoRa: SX1262

**Goal:** a sensor node that sends over LoRa and hears its answer.

**To do**
- Model of the SX1262 (commands, BUSY, DIO1, buffer, IRQ flags, time on air by the datasheet's formula) and `services.lora`: the other end.
- Driver in verino-drivers, native tests, spike with twins on three families, a workbench task.

**Done when:** the pairs behave; time on air in the report equals the formula.

**Out of scope:** LoRaWAN, range, interference.
