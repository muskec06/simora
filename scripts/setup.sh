#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Start of every session. `setup.sh`: Python packages. `setup.sh engines`: also Renode and the patched QEMU.
set -o pipefail
cd "$(dirname "$0")/.."
RENODE_VERSION=1.17.0
cache="${XDG_CACHE_HOME:-$HOME/.cache}/simora"
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt >/tmp/simora-pip.log 2>&1 \
  || { tail -5 /tmp/simora-pip.log; echo "setup: pip failed"; exit 1; }
for r in verino verino-drivers; do
  [ -d "../$r" ] || echo "setup: ../$r is missing (add muskec06/$r to the session and clone it); its tests are skipped"
done
if [ "$1" = engines ]; then
  mkdir -p "$cache"
  if [ ! -x "$cache/renode/renode" ]; then
    curl -fsSL -o "$cache/renode.tar.gz" "https://github.com/renode/renode/releases/download/v$RENODE_VERSION/renode-$RENODE_VERSION.linux-portable.tar.gz" \
      && mkdir -p "$cache/renode" && tar xzf "$cache/renode.tar.gz" -C "$cache/renode" --strip-components=1 \
      || { echo "setup: Renode download failed"; exit 1; }
    rm -f "$cache/renode.tar.gz"
  fi
  if [ ! -x "$cache/qemu/build/qemu-system-xtensa" ] || [ ! -x "$cache/qemu/build-riscv/qemu-system-riscv32" ]; then
    sudo=""; [ "$(id -u)" = 0 ] || sudo=sudo
    { $sudo apt-get update -qq; $sudo apt-get install -y -qq build-essential ninja-build pkg-config libglib2.0-dev \
        libpixman-1-dev libslirp-dev libgcrypt20-dev flex bison python3-venv; } >/tmp/simora-apt.log 2>&1
    sh simora/engines/qemu-build.sh "$cache" >/tmp/simora-qemu.log 2>&1 \
      || { tail -15 /tmp/simora-qemu.log; echo "setup: QEMU build failed"; exit 1; }
  fi
  echo "setup: engines ok (Renode $RENODE_VERSION, QEMU xtensa and riscv32)"
fi
echo "setup: ok ($(.venv/bin/python --version))"
