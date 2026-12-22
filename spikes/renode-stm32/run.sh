#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds tests/renode and runs it on Renode's STM32F4 model. Needs a Renode portable build:
#   RENODE=/path/to/renode_1.17.0_portable/renode sh tests/renode/run.sh
# Prints the RENODE lines; exit status 0 when every check passed.
set -e
cd "$(dirname "$0")"
: "${VERINO_DIR:?set VERINO_DIR to a Verino checkout}"
: "${RENODE:?set RENODE to the renode executable}"
env=renode_f411
[ "${DMA:-0}" = 1 ] && env=renode_f411_dma
pio run -s -e $env
out=$(mktemp)
elf="$(pwd)/.pio/build/$env/firmware.elf"
sed -e "s|\$elf|@$elf|; s|\$out|@$out|" run.resc > .pio/run.resc
if [ "${DMA:-0}" = 1 ]; then   # Simora's DMA in place of Renode's (STM32DMA runs ahead of the peripheral)
  tz="$(cd ../../simora/engines && pwd)"
  sed 's/DMA.STM32DMA/DMA.SimoraStm32F4Dma/' "$(dirname "$RENODE")/platforms/cpus/stm32f4.repl" > .pio/stm32f4-tz.repl
  sed -i "s|@platforms/cpus/stm32f4.repl|@$(pwd)/.pio/stm32f4-tz.repl|; s|^mach create|include @$tz/Stm32F4Dma.cs\nmach create|" .pio/run.resc
fi
timeout 300 "$RENODE" --disable-gui --console --plain -e "include @$(pwd)/.pio/run.resc" > .pio/renode.log 2>&1 || true
grep RENODE "$out" || { echo "no output; see .pio/renode.log"; exit 1; }
grep -q "RENODE DONE" "$out" || exit 1
done_line=$(grep "RENODE DONE" "$out")
passed=$(echo "$done_line" | sed 's|.*DONE \([0-9]*\)/\([0-9]*\).*|\1|')
total=$(echo "$done_line" | sed 's|.*DONE \([0-9]*\)/\([0-9]*\).*|\2|')
[ "$passed" = "$total" ]
