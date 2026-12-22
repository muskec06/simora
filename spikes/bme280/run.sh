#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Simora S0-02: builds the firmware, starts the BME280 model, runs Renode, checks the output.
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=.../renode sh run.sh
# Pass: the first readings are the model's reference values (25.08 C), and after the script sets
# 31.5 C at t = 2 s the firmware reports 31.50 C. CHIP_ID=0x58 runs the negative twin (a BMP280 answers).
set -e
cd "$(dirname "$0")"
: "${VERINO_DIR:?}" "${VERINO_DRIVERS_DIR:?}" "${RENODE:?}"
port=${PORT:-5555}
pio run -s -e renode_f411
mkdir -p .pio/run
out="$(pwd)/.pio/run/uart.log"; : > "$out"
python3 model_server.py --port "$port" --trace .pio/run/trace.log --raw .pio/run/raw.log ${CHIP_ID:+--chip-id $CHIP_ID} &
srv=$!
trap 'kill $srv 2>/dev/null' EXIT
sleep 0.5
sed -e "s|\$cs|@$(pwd)/../../simora/engines/SocketI2C.cs|; s|\$elf|@$(pwd)/.pio/build/renode_f411/firmware.elf|; s|\$out|@$out|; s|\$port|$port|" \
  run.resc > .pio/run/run.resc
start=$(date +%s)
timeout 300 "$RENODE" --disable-gui --console --plain -e "include @$(pwd)/.pio/run/run.resc" > .pio/run/renode.log 2>&1 || true
echo "wall time: $(( $(date +%s) - start )) s"
grep SIMORA "$out" || { echo "no output; see .pio/run/renode.log"; exit 1; }
if [ -n "$CHIP_ID" ]; then   # negative twin: a BMP280 (0x58) must be refused by name, with no reading
  grep -q "BME280 FAIL" "$out" && ! grep -q "SIMORA T=" "$out" && { echo "PASS (refused as expected)"; exit 0; }
  echo "FAIL: the wrong chip was accepted"; exit 1
fi
grep -q "SIMORA T=25.08 P=10065[0-9] H=55.0" "$out" || { echo "FAIL: reference reading missing"; exit 1; }
grep -q "SIMORA T=31.50" "$out" || { echo "FAIL: 31.50 C never reported"; exit 1; }
echo "PASS"
