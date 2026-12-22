#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# What .github/workflows/ci.yml does, on one machine: unit tests, then every scenario with its failing twin
# for the engines that are set up (. scripts/env.sh, or set RENODE / QEMU_XTENSA / VERINO_DIR).
set -e
cd "$(dirname "$0")/.."
python3 -m pytest tests -q
python3 checks/driver_evidence.py
[ -n "$VERINO_DRIVERS_DIR" ] && python3 checks/driver_evidence.py matrix   # every driver on every chip family, or the reason
python3 checks/verino_examples.py
sh spikes/bme280/check.sh
[ -n "$VERINO_DRIVERS_DIR" ] && sh spikes/cellular/check.sh   # Quectel modem model + driver (S3-11b)
[ -n "$RENODE" ] && DMA=1 sh spikes/renode-stm32/run.sh   # STM32 DMA paths on Simora's DMA model
# a debugger and the time slices (plan S3-08e); needs the built spike firmwares
[ -f spikes/i2c-env/.pio/build/esp32c3/firmware.elf ] && python3 checks/gdb_slices.py spikes/i2c-env/sim/scenario-esp32c3.yaml
[ -n "$RENODE" ] && [ -f spikes/i2c-sht4x-early/.pio/build/blackpill/firmware.elf ] && \
  python3 checks/gdb_slices.py spikes/i2c-sht4x-early/sim/scenario-blackpill.yaml
[ -n "$RENODE" ] && [ -n "$VERINO_DIR" ] && python3 checks/gps_pace.py   # service bytes arrive on virtual time
# board checklists against the simulated firmware (S3-04c); needs Verino's tools/hwcheck.py
[ -n "$VERINO_DIR" ] && python3 checks/hwcheck_sim.py
[ -n "$VERINO_DRIVERS_DIR" ] && python3 checks/parity.py dry   # the parity kit with Simora in the place of the board (phase-5/02)
python3 -c "import playwright" 2>/dev/null && command -v google-chrome >/dev/null && python3 checks/web_page.py   # the page, with builds
echo "ci: PASS"
