# Phase 6 — older handoff notes

### phase-6/01-driver-matrix — done (2d697a4)
- What exists: checks/driver_evidence.py (`record-all [spike]`, `matrix`, `family()`), checks/driver_gaps.yaml (reasons),
  "also" boards in spikes/*/sim/run.json; 38 drivers on Xtensa, RISC-V, F4 and two more STM32 families, but ws2812
- Engine faults found: F103 pins ignored open drain (PinParts.cs `WatchMode`); the S3's cores stayed at 40 MHz, so
  busy-waits ran four times long (qemu-patches/0010; docs/upstream/espressif-qemu-s3-cpu-clock.md)
- Workbench: without an I2C part a small chip's I2C pins are free (a keypad fits the ESP32-C3)
- Run: `python3 checks/driver_evidence.py matrix`; next step will use: simora/engines/qemu.py, qemu-build.sh
- 366 of 366 pairs passed in Actions at c14abb4. Open: ws2812 has no STM32 backend (candidate for 6/04)
