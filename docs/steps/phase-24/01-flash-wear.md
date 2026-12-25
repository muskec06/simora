# Phase 24 / 01 — Flash wear

**Goal:** a firmware that saves a setting every second passes every test and kills its flash within days. Simora counts the erases and says so.

**To do**
- Every engine that can tells each sector erase with its time: STM32 (Renode's and Simora's flash units), nRF52840, i.MX RT1064, QEMU (ESP32, S3, C3).
- Endurance per chip from its data sheet (erase cycles); life at the run's pace = endurance x time between erases of the most used sector.
- Report `flash_wear`; a note in the hint, the workbench and for the assistant when a sector would last less than a year.

**Done when:** a firmware with a known interval gives the life of the formula on one board per flash unit; twin: a slow writer gives no note.

**Out of scope:** bits that fail with wear, data retention, esp-emulator (no access to its flash), external parts (W25Q, EEPROM) unless it is free.
