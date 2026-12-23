#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Start of every session. `setup.sh`: Python packages. `setup.sh engines`: also Renode, the patched QEMU and esp-emu;
# `setup.sh esp-emu`: Python packages and esp-emu only.
set -o pipefail
cd "$(dirname "$0")/.."
RENODE_VERSION=1.17.0
ESP_EMU_VERSION=1.6.0
cache="${XDG_CACHE_HOME:-$HOME/.cache}/simora"
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt >/tmp/simora-pip.log 2>&1 \
  || { tail -5 /tmp/simora-pip.log; echo "setup: pip failed"; exit 1; }
for r in verino verino-drivers; do
  [ -d "../$r" ] || echo "setup: ../$r is missing (add muskec06/$r to the session and clone it); its tests are skipped"
done
if [ "$1" = engines ] || [ "$1" = esp-emu ]; then   # Espressif's program for the ESP32-C6, from its own release page (T-023)
  mkdir -p "$cache/esp-emu"
  case "$(uname -m)" in
    aarch64|arm64) emu=aarch64 sum=c13ae18cf8733aa95242a3c232b281b597ab5bc36b80d0fdf0bdf66149217f3f ;;
    *) emu=x86_64 sum=702c6b3e10eeca2634c4a760cb7f03997a47cbf30c58fc155c95f7b610402dec ;;
  esac
  emu="esp-emu-$ESP_EMU_VERSION-$emu-unknown-linux-gnu"
  if [ ! -x "$cache/esp-emu/esp-emu" ]; then
    { curl -fsSL -o "$cache/$emu.tar.gz" "https://github.com/espressif/esp-emulator/releases/download/v$ESP_EMU_VERSION/$emu.tar.gz" \
      && echo "$sum  $cache/$emu.tar.gz" | sha256sum -c --quiet \
      && tar xzf "$cache/$emu.tar.gz" -C "$cache/esp-emu" --strip-components=1 "$emu/esp-emu"; } >/tmp/simora-esp-emu.log 2>&1 \
      || echo "setup: esp-emu $ESP_EMU_VERSION not installed ($(tail -1 /tmp/simora-esp-emu.log)): put the program in $cache/esp-emu/; ESP32-C6 scenarios are skipped"
    rm -f "$cache/$emu.tar.gz"
  fi
fi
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
