#!/bin/sh
# What .github/workflows/ci.yml does, on one machine: unit tests, then every scenario with its failing twin
# for the engines that are set up (source /home/claude/tz-env.sh, or set RENODE / QEMU_XTENSA / VERINO_DIR).
set -e
cd "$(dirname "$0")/.."
python3 -m pytest tests -q
python3 checks/driver_evidence.py
python3 checks/verino_examples.py
sh spikes/bme280/check.sh
[ -n "$RENODE" ] && DMA=1 sh spikes/renode-stm32/run.sh   # STM32 DMA paths on Simora's DMA model
echo "ci: PASS"
