#!/bin/sh
# Builds tests/renode and runs it on Renode's STM32F4 model. Needs a Renode portable build:
#   RENODE=/path/to/renode_1.17.0_portable/renode sh tests/renode/run.sh
# Prints the RENODE lines; exit status 0 when every check passed.
set -e
cd "$(dirname "$0")"
: "${VERINO_DIR:?set VERINO_DIR to a Verino checkout}"
: "${RENODE:?set RENODE to the renode executable}"
pio run -s
out=$(mktemp)
elf="$(pwd)/.pio/build/renode_f411/firmware.elf"
sed -e "s|\$elf|@$elf|; s|\$out|@$out|" run.resc > .pio/run.resc
timeout 300 "$RENODE" --disable-gui --console --plain -e "include @$(pwd)/.pio/run.resc" > .pio/renode.log 2>&1 || true
grep RENODE "$out" || { echo "no output; see tests/renode/.pio/renode.log"; exit 1; }
grep -q "RENODE DONE" "$out" || exit 1
done_line=$(grep "RENODE DONE" "$out")
passed=$(echo "$done_line" | sed 's|.*DONE \([0-9]*\)/\([0-9]*\).*|\1|')
total=$(echo "$done_line" | sed 's|.*DONE \([0-9]*\)/\([0-9]*\).*|\2|')
[ "$passed" = "$total" ]
