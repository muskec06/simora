# Phase 48 / 01 — Every driver has its own evidence on every ESP32

**Goal:** the drivers' manifests name the ESP32-S3 and the ESP32-C5 from runs, and docs/parts.md has no "not run".

**To do**
- spikes of the drivers: environments and scenarios with twins for the S3 (8 of 47 have them) and the C5 (1 of 47); `python3 checks/driver_evidence.py record-all`.
- `s3` becomes a family of its own in checks/driver_evidence.py; c5 and s3 join the matrix's gaps.
- docs/parts.md: the tasks on `esp32c3-wroom02`, `esp32s3-wroom1` and `esp32s3-wroom1-n8`.

**Done when:** `driver_evidence.py matrix` has no open gap with both families in it; parts that esp-emulator is too slow for keep their written reason.

**Out of scope:** new drivers; any comparison with a board.
