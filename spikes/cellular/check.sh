#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Quectel modem spike (S3-11b/c), per engine that is set up: each scenario must pass (exit 0) and its twin, built
# with -DSIM_BROKEN, must fail (exit 1) at the step named: HTTP at step 7 (online again after the network
# returned), TLS at step 3 (the reply: the twin trusts the old CA), MQTT at step 10 (the command after the reconnect: the twin does not subscribe again).
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=... QEMU_XTENSA=... sh check.sh
set -e
cd "$(dirname "$0")"
spike=$(pwd)
envs=""
[ -n "$RENODE" ] && envs="$envs -e blackpill_f411ce -e blackpill_broken -e blackpill_mqtt -e blackpill_mqtt_broken -e blackpill_tls -e blackpill_tls_broken"
[ -n "$QEMU_XTENSA" ] && envs="$envs -e esp32dev -e esp32dev_broken -e esp32dev_mqtt -e esp32dev_mqtt_broken"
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
[ -n "$RENODE" ] && { pair scenario-blackpill scenario-blackpill-fail 7; pair scenario-blackpill-mqtt scenario-blackpill-mqtt-fail 10; pair scenario-blackpill-tls scenario-blackpill-tls-fail 3; }
[ -n "$QEMU_XTENSA" ] && { pair scenario-esp32 scenario-esp32-fail 7; pair scenario-esp32-mqtt scenario-esp32-mqtt-fail 10; }
other_family() {   # other_family <scenario>: the same firmware against the other Quectel family must pass too
  case "$1" in *tls*) from=ec200u to=eg91xn ;; *) from=eg91xn to=ec200u ;; esac
  sed "s/family: $from/family: $to/" "$spike/sim/$1.yaml" > "$spike/sim/.family-$1.yaml"
  python3 -m simora run "$spike/sim/.family-$1.yaml"
  rm -f "$spike/sim/.family-$1.yaml"
  echo "check: $1 passes with family $to too"
}
[ -n "$RENODE" ] && { other_family scenario-blackpill; other_family scenario-blackpill-mqtt; other_family scenario-blackpill-tls; }
echo "check: PASS"
