#!/bin/sh
# Network check (S1-09, S1-10 link loss): Verino's net_http and net_mqtt examples pass their scenarios on QEMU, and their
# twins fail at the step named. Services (HTTP stub, MQTT broker) are run by the scenarios themselves.
#   VERINO_DIR=... QEMU_XTENSA=... sh spikes/net-esp32/check.sh
set -e
: "${VERINO_DIR:?}" "${QEMU_XTENSA:?}"
cd "$(dirname "$0")/../.."
for ex in net_http net_mqtt; do (cd "$VERINO_DIR/examples/$ex" && pio run -s -e esp32dev_sim); done
pair() {   # pair <example> <step where the twin must fail> [scenario name, default scenario]
  s="$VERINO_DIR/examples/$1/sim"; n=${3:-scenario}
  python3 -m tezgah run "$s/$n.yaml" --out "/tmp/tezgah-check/$1-$n"
  set +e
  python3 -m tezgah run "$s/$n-fail.yaml" --out "/tmp/tezgah-check/$1-$n-fail"; rc=$?
  set -e
  [ "$rc" = 1 ] || { echo "$1/$n twin should fail with exit 1, got $rc"; exit 1; }
  python3 -c "import json,sys; r=json.load(open('/tmp/tezgah-check/$1-$n-fail/report.json')); sys.exit(0 if r['steps'][$2-1]['result']=='fail' else 1)"
  echo "check: $1/$n passes, its twin fails at step $2"
}
pair net_http 2
pair net_http 3 scenario-link
pair net_mqtt 5
echo "check: PASS"
