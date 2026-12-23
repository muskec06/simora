# phase-6/04b — RFID reader

**Goal:** driver, model, scenario with twin and workbench part for one 13.56 MHz reader with a public datasheet
(first candidate: NXP MFRC522 on SPI; it has a register map and a FIFO, and its breakout is the common one).

**Scope:** version, soft reset, REQA/WUPA, anticollision and select (UID of 4 and 7 bytes), HALT. A card is an input of
the model: its UID, or none. Strict timing: the reader's timer decides that no card answered.

**Done when:** `sim` on Xtensa, RISC-V, F4 and two more STM32 families, with failing twins; the page can put a card on
the reader and take it away.

**Result:** driver `mfrc522` (verino-drivers), model mfrc522 with a card that keeps the states, frame times and 5 ms
start of the data sheets, spikes/rfid on seven boards with twins, task card-access. A model input can now be text
(`type: uid`): in a scenario, in the assistant's `set_input` and in the page ("Put on", "Take away"). The driver reports
two cards as a collision and does not sort them out; the model has one card.

**Out of scope:** MIFARE Classic authentication (Crypto1) and sector data, NFC peer-to-peer, other readers.
