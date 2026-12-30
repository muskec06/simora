#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds and runs scenarios with their failing twins, by example or spike name; without names all of them.
#   bash scripts/scenarios.sh [name ...]      JOBS=2 runs two examples at a time (default 1)
# Prints the failures and a summary; the full list is in /tmp/simora-scenarios.log.
cd "$(dirname "$0")/.."
. scripts/env.sh
[ -d "$VERINO_DIR" ] || { echo "scenarios: needs ../verino"; exit 2; }
log=/tmp/simora-scenarios.log
[ $# -gt 0 ] || set -- $(for d in "$VERINO_DIR"/examples/*/sim spikes/*/sim; do basename "$(dirname "$d")"; done | sort -u)
python3 -c 'import os; from simora.engines.renode import compile_models as c; e = os.environ.get("RENODE"); assert not e or c(e)' \
  || { echo "scenarios: a C# model does not compile"; exit 1; }
printf '%s\n' "$@" | xargs -P "${JOBS:-1}" -I{} sh -c \
  'o=$(python3 checks/verino_examples.py --slim "{}" 2>&1) || echo "$o" | grep -q "^FAIL" || o="$o
FAIL {}: the check itself stopped"; echo "$o"' >"$log"
grep -E '^(FAIL|skip|error)|Error' "$log" | sort | uniq | head -40
ok=$(grep -c '^ok ' "$log"); fail=$(grep -c '^FAIL ' "$log"); skip=$(grep -c '^skip ' "$log")
awk -v s=$SECONDS '$1 == "time" {b[$3] += $5; r[$3] += $7; B += $5; n[$3]++}
  END {for (e in b) printf "time: %s: %d pairs, %d s of builds, %d s of runs (up to JOBS at once)\n", e, n[e], b[e], r[e]; if (s) printf "time: %d s in all, a build went on in %d %% of it\n", s, 100 * B / s}' "$log"
echo "scenarios: $ok pairs ok, $fail failed, $skip skipped ($# names)"
[ "$ok" -gt 0 ] && [ "$fail" = 0 ]
