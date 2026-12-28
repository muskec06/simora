#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds Espressif's QEMU (ESP32) with Simora's patch: an I2C bridge to external device models, exact
# virtual-time run control, a GPIO register model with interrupts and a pin channel, SPI DMA with a bridge, and a CAN bus bridge for the TWAI. Result: $DIR/qemu/build/qemu-system-xtensa (export it as QEMU_XTENSA).
#   sh simora/engines/qemu-build.sh [DIR]      (default DIR: ~/.cache/simora)
# Needs: git, ninja, python3-venv, a C compiler, pkg-config, glib2, pixman, libslirp, libgcrypt (Debian/Ubuntu:
# build-essential pkg-config libglib2.0-dev libpixman-1-dev libslirp-dev libgcrypt20-dev flex bison python3-venv).
# QEMU is GPL-2.0; the patches are GPL-2.0-or-later and stay with QEMU (Simora talks to it over sockets, T-003).
# The extra C flag: the bundled libfdt builds with -Werror and newer glibc headers make it warn (Ubuntu runners, 2026-12).
set -e
quiet=--extra-cflags=-Wno-error=discarded-qualifiers; [ "$(uname -s)" = Darwin ] && quiet=--extra-cflags=   # a name that only GCC knows
TAG=esp-develop-9.2.2-20260417
DIR=${1:-$HOME/.cache/simora}
PATCHES="$(cd "$(dirname "$0")" && pwd)/qemu-patches"
mkdir -p "$DIR"
cd "$DIR"
[ -d qemu ] || git clone -q --depth 1 -b "$TAG" https://github.com/espressif/qemu.git qemu
cd qemu
for p in "$PATCHES"/*.patch; do   # in order; one that no longer applies is in the tree from an earlier build
  if git apply --check "$p" 2>/dev/null; then git apply "$p"; else echo "skip $(basename "$p") (already applied)"; fi
done
mkdir -p build
cd build
[ -f build.ninja ] || ../configure --target-list=xtensa-softmmu --enable-gcrypt --enable-slirp --disable-docs \
  --disable-werror "$quiet" --disable-user --disable-capstone --disable-vnc --disable-sdl --disable-gtk --disable-opengl \
  --disable-tools
ninja qemu-system-xtensa
echo "QEMU_XTENSA=$(pwd)/qemu-system-xtensa"
# ESP32-C3 (RISC-V): a second build directory, qemu-system-riscv32 (SIMORA_RISCV=0 skips it)
if [ "${SIMORA_RISCV:-1}" = 1 ]; then
  cd ..
  mkdir -p build-riscv
  cd build-riscv
  [ -f build.ninja ] || ../configure --target-list=riscv32-softmmu --enable-gcrypt --enable-slirp --disable-docs \
    --disable-werror "$quiet" --disable-user --disable-capstone --disable-vnc --disable-sdl --disable-gtk --disable-opengl \
    --disable-tools
  ninja qemu-system-riscv32
  echo "QEMU_RISCV32=$(pwd)/qemu-system-riscv32"
fi
