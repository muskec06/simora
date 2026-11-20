#!/bin/sh
# S0-06 check: the scenario must pass (exit 0) and its twin must fail (exit 1) at step 3.
#   VERINO_DIR=... VERINO_DRIVERS_DIR=... RENODE=... sh check.sh
set -e
cd "$(dirname "$0")"
pio run -s -e renode_f411
cd ../..
python3 -m tezgah run spikes/renode-bme280/scenario.yaml
set +e
python3 -m tezgah run spikes/renode-bme280/scenario-fail.yaml; rc=$?
set -e
[ "$rc" = 1 ] || { echo "the twin should fail with exit 1, got $rc"; exit 1; }
python3 -c "import json,sys; r=json.load(open('spikes/renode-bme280/.tezgah/scenario-fail/report.json')); sys.exit(0 if r['steps'][2]['result']=='fail' else 1)"
echo "check: PASS (scenario passes, twin fails at step 3)"
