#!/bin/sh
# Quectel modem spike (S3-11b), per engine that is set up: the scenario must pass (exit 0) and its twin, built
# with -DSIM_BROKEN, must fail (exit 1) at step 7 (online again after the network returned).
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=... QEMU_XTENSA=... sh check.sh
set -e
cd "$(dirname "$0")"
spike=$(pwd)
envs=""
[ -n "$RENODE" ] && envs="$envs -e blackpill_f411ce -e blackpill_broken"
[ -n "$QEMU_XTENSA" ] && envs="$envs -e esp32dev -e esp32dev_broken"
[ -n "$envs" ] || { echo "set RENODE and/or QEMU_XTENSA"; exit 2; }
pio run -s $envs
cd ../..
pair() {   # pair <scenario> <twin> <step where the twin must fail>
  python3 -m simora run "$spike/sim/$1.yaml"
  set +e
  python3 -m simora run "$spike/sim/$2.yaml"; rc=$?
  set -e
  [ "$rc" = 1 ] || { echo "$2 should fail with exit 1, got $rc"; exit 1; }
  python3 -c "import json,sys; r=json.load(open('$spike/sim/.simora/$2/report.json')); sys.exit(0 if r['steps'][$3-1]['result']=='fail' else 1)"
  echo "check: $1 passes, $2 fails at step $3"
}
[ -n "$RENODE" ] && pair scenario-blackpill scenario-blackpill-fail 7
[ -n "$QEMU_XTENSA" ] && pair scenario-esp32 scenario-esp32-fail 7
echo "check: PASS"
