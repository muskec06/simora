#!/bin/sh
# S0 check: each scenario must pass (exit 0) and its twin must fail (exit 1) at step 3, on every engine
# that is set up: Renode (STM32, RENODE) and QEMU (ESP32, QEMU_XTENSA; see tezgah/engines/qemu-build.sh).
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=... QEMU_XTENSA=... sh check.sh
set -e
cd "$(dirname "$0")"
spike=$(pwd)
envs=""
[ -n "$RENODE" ] && envs="$envs -e renode_f411"
[ -n "$QEMU_XTENSA" ] && envs="$envs -e qemu_esp32"
[ -n "$envs" ] || { echo "set RENODE and/or QEMU_XTENSA"; exit 2; }
pio run -s $envs
cd ../..
pair() {   # pair <scenario> <twin>
  python3 -m tezgah run "$spike/$1.yaml"
  set +e
  python3 -m tezgah run "$spike/$2.yaml"; rc=$?
  set -e
  [ "$rc" = 1 ] || { echo "$2 should fail with exit 1, got $rc"; exit 1; }
  python3 -c "import json,sys; r=json.load(open('$spike/.tezgah/$2/report.json')); sys.exit(0 if r['steps'][2]['result']=='fail' else 1)"
  echo "check: $1 passes, $2 fails at step 3"
}
[ -n "$RENODE" ] && pair scenario scenario-fail
[ -n "$QEMU_XTENSA" ] && pair scenario-esp32 scenario-esp32-fail
echo "check: PASS"
