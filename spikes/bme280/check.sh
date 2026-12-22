#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Check per engine that is set up (Renode: STM32, RENODE; QEMU: ESP32, QEMU_XTENSA, see
# simora/engines/qemu-build.sh): first the bridge probe (reads of 1..5 bytes, S1-02), then the scenario;
# each must pass (exit 0) and its twin must fail (exit 1) at the step named.
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=... QEMU_XTENSA=... sh check.sh
set -e
cd "$(dirname "$0")"
spike=$(pwd)
envs=""
[ -n "$RENODE" ] && envs="$envs -e renode_f411 -e renode_probe"
[ -n "$QEMU_XTENSA" ] && envs="$envs -e qemu_esp32 -e qemu_probe"
[ -n "$envs" ] || { echo "set RENODE and/or QEMU_XTENSA"; exit 2; }
pio run -s $envs
cd ../..
# LabWired's device files are not Simora's: a checkout without them skips those pairs (T-011)
lw=$(python3 -c "from simora.labwired import devices_dir as d; print(d() if (d() / 'bme280.yaml').exists() else '')")
[ -n "$lw" ] || echo "check: skip the labwired pairs (no LABWIRED_DEVICES)"
pair() {   # pair <scenario> <twin> <step where the twin must fail>
  python3 -m simora run "$spike/$1.yaml"
  set +e
  python3 -m simora run "$spike/$2.yaml"; rc=$?
  set -e
  [ "$rc" = 1 ] || { echo "$2 should fail with exit 1, got $rc"; exit 1; }
  python3 -c "import json,sys; r=json.load(open('$spike/.simora/$2/report.json')); sys.exit(0 if r['steps'][$3-1]['result']=='fail' else 1)"
  echo "check: $1 passes, $2 fails at step $3"
}
if [ -n "$RENODE" ]; then pair probe-renode probe-renode-fail 5; pair scenario scenario-fail 3; [ -z "$lw" ] || pair scenario-labwired scenario-labwired-fail 1; fi
if [ -n "$QEMU_XTENSA" ]; then pair probe-esp32 probe-esp32-fail 5; pair scenario-esp32 scenario-esp32-fail 3; [ -z "$lw" ] || pair scenario-esp32-labwired scenario-esp32-labwired-fail 1; pair scenario-esp32-verino-board scenario-esp32-verino-board-fail 1; fi
echo "check: PASS"
