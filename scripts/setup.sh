#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Start of every session. `setup.sh`: Python packages. `setup.sh engines`: also Renode, the patched QEMU and esp-emu;
# `setup.sh esp-emu`: Python packages and esp-emu only.
set -o pipefail
cd "$(dirname "$0")/.."
cache="${XDG_CACHE_HOME:-$HOME/.cache}/simora"
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt >/tmp/simora-pip.log 2>&1 \
  || { tail -5 /tmp/simora-pip.log; echo "setup: pip failed"; exit 1; }
for r in verino verino-drivers; do
  [ -d "../$r" ] || echo "setup: ../$r is missing (add muskec06/$r to the session and clone it); its tests are skipped"
done
. scripts/env.sh
if [ "$1" = esp-emu ]; then python -m simora setup --only-esp-emu >/tmp/simora-esp-emu.log 2>&1 || { tail -3 /tmp/simora-esp-emu.log; echo "setup: ESP32-C5 and C6 scenarios are skipped"; }; fi
if [ "$1" = engines ]; then   # the simulators as every user gets them (simora/install.py); a QEMU that is packed already: SIMORA_QEMU_PACK=<folder>
  python -m simora setup --esp-emu ${SIMORA_QEMU_PACK:+--qemu "$SIMORA_QEMU_PACK"} >/tmp/simora-setup.log 2>&1
  grep -E "^(Renode|QEMU|esp-emulator): " /tmp/simora-setup.log
  [ -x "$cache/renode/renode" ] || { echo "setup: Renode is missing"; exit 1; }
  if [ ! -x "$cache/qemu-pack/bin/qemu-system-xtensa" ] && { [ ! -x "$cache/qemu/build/qemu-system-xtensa" ] || [ ! -x "$cache/qemu/build-riscv/qemu-system-riscv32" ]; }; then
    sudo=""; [ "$(id -u)" = 0 ] || sudo=sudo
    { $sudo apt-get update -qq; $sudo apt-get install -y -qq build-essential ninja-build pkg-config libglib2.0-dev \
        libpixman-1-dev libslirp-dev libgcrypt20-dev flex bison python3-venv; } >/tmp/simora-apt.log 2>&1
    sh simora/engines/qemu-build.sh "$cache" >/tmp/simora-qemu.log 2>&1 \
      || { tail -15 /tmp/simora-qemu.log; echo "setup: QEMU build failed"; exit 1; }
  fi
  .venv/bin/python -m simora doctor >/tmp/simora-doctor.log || { grep -E "^(missing|broken)" /tmp/simora-doctor.log; exit 1; }
  echo "setup: engines ok ($(grep -c '^ok.*:' /tmp/simora-doctor.log) programs)"
fi
echo "setup: ok ($(.venv/bin/python --version))"
