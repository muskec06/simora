# Phase 26 / 02 — Flash life from the bytes written

**Goal:** an app that saves rarely gets a flash life too, not "not known".

**Known:** simora/flashwear.py needs three erases of one sector; an app that saves 20 bytes an hour never gets there in a run.

**To do**
- Count the bytes programmed (Renode and QEMU), and derive the erases from the store: bytes a day / size of the settings area. The formula stands in the report.
- Compare with the counted erases on spikes/flash-wear, where both are known.
- esp-emulator (ESP32-C5, C6): find out whether its flash file or its log shows erases or writes. If not, the limit stays.

**Done when:** on spikes/flash-wear both ways agree within the layout's own rounding on every board; an app with one save a minute gets its years; its twin asks for more.

**Out of scope:** flash that really wears out; external flash parts.
