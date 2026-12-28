#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Packs the patched QEMU (ESP32, S3, C3) for computers without a compiler, and beside it the source that belongs to it (GPL-2.0).
#   scripts/qemu-pack.sh build DIR OUT   on a fresh Ubuntu 22.04 as root (its glibc 2.35 is the oldest that the programs then need): packages, build, pack
#   scripts/qemu-pack.sh pack DIR OUT    packs what qemu-build.sh built in DIR
#   scripts/qemu-pack.sh name            the archive's name: QEMU tag, hash of the patches, system
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
tag=$(sed -n 's/^TAG=//p' "$here/simora/engines/qemu-build.sh")
name="simora-qemu-${tag#esp-develop-}-$(cat "$here"/simora/engines/qemu-patches/*.patch | sha256sum | cut -c1-12)-linux-$(uname -m)"
[ "${1:-}" = name ] && { echo "$name"; exit; }
dir=$2 out=$3
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
mkdir -p "$dir" "$out"
if [ "$1" = build ]; then   # only the libraries that are named here end up in the programs
  sed -i -E 's/^# deb-src/deb-src/; s|^deb-src http://ports.ubuntu.com/ubuntu-ports/?|deb-src http://archive.ubuntu.com/ubuntu/|' /etc/apt/sources.list   # arm64: the sources are the same
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends ca-certificates git build-essential ninja-build pkg-config python3-venv python3-tomli flex bison patchelf \
    xz-utils dpkg-dev libglib2.0-dev libpixman-1-dev libslirp-dev libgcrypt20-dev >/dev/null
  sh "$here/simora/engines/qemu-build.sh" "$dir"
fi

top="$dir/pack/$name" src="$dir/pack/$name-source"
rm -rf "$dir/pack"
mkdir -p "$top"/{bin,lib,share/qemu,licenses} "$src"/{libraries,simora}
cp "$dir/qemu/build/qemu-system-xtensa" "$dir/qemu/build-riscv/qemu-system-riscv32" "$top/bin/"
# every ROM that hw/xtensa and hw/riscv ask for by name
for rom in $(cd "$dir/qemu/hw" && grep -ho '"esp32[^"]*rom[^"]*\.bin"' xtensa/esp32*.c riscv/esp32*.c | tr -d '"' | sort -u); do
  install -m 644 "$dir/qemu/pc-bios/$rom" "$top/share/qemu/"
done
# the libraries that a plain Linux may lack: all but the C library's own
ldd "$top"/bin/* | awk '$3 ~ /^\// {print $3}' | sort -u | grep -Ev '/(libc|libm|libdl|librt|libpthread|libresolv|ld-linux[^/]*)\.so' > "$dir/pack/libs"
while read -r lib; do
  cp -L "$lib" "$top/lib/"
  pkg=$(dpkg -S "$lib" 2>/dev/null || dpkg -S "/usr$lib" 2>/dev/null || dpkg -S "${lib#/usr}")
  pkg=${pkg%%:*}
  cp "/usr/share/doc/$pkg/copyright" "$top/licenses/$pkg.txt"
  dpkg-query -W -f '${source:Package}=${source:Version}\n' "$pkg"
done < "$dir/pack/libs" | sort -u > "$dir/pack/sources"
strip "$top"/bin/*
for f in "$top"/bin/*; do patchelf --force-rpath --set-rpath '$ORIGIN/../lib' "$f"; done
for f in "$top"/lib/*; do chmod 644 "$f"; done
cp "$dir/qemu/COPYING" "$top/licenses/QEMU-GPL-2.0.txt"
cp "$dir/qemu/LICENSE" "$top/licenses/QEMU.txt"
cat > "$top/README.txt" <<EOF
Espressif's QEMU ($tag) with Simora's patches, for the ESP32, ESP32-S3 and ESP32-C3. It is a program of its own under the GNU GPL, version 2
(licenses/), not part of Simora and not under Simora's licence. The source of the programs, the patches and the libraries in lib/:
$name-source.tar.xz, delivered beside this archive.
Use: QEMU_XTENSA=<here>/bin/qemu-system-xtensa QEMU_RISCV32=<here>/bin/qemu-system-riscv32
Built on $(. /etc/os-release && echo "$PRETTY_NAME"); needs glibc $(objdump -T "$top"/bin/* "$top"/lib/* | grep -o 'GLIBC_[0-9.]*' | sort -Vu | tail -1 | cut -d_ -f2) or newer.
EOF
# the source: the patched tree as it was built, with what the build fetched into subprojects/, the patches and scripts, and the libraries' packages
tar -C "$dir" --exclude=qemu/.git --exclude=qemu/build --exclude=qemu/build-riscv -cf "$dir/pack/$name-source/qemu.tar" qemu
cp -r "$here/simora/engines/qemu-patches" "$here/simora/engines/qemu-build.sh" "$here/scripts/qemu-pack.sh" "$src/simora/"
cp "$dir/pack/sources" "$src/libraries/packages.txt"
if [ "$1" = build ]; then (cd "$src/libraries" && xargs apt-get source -qq --download-only < packages.txt); fi
pack() { tar -C "$dir/pack" --sort=name --owner=0 --group=0 --numeric-owner --mtime=2026-01-01 -c "$1"; }
pack "$name" | gzip -n9 > "$out/$name.tar.gz"
pack "$name-source" | xz -T0 -3 > "$out/$name-source.tar.xz"
rm -rf "$dir/pack"
(cd "$out" && sha256sum "$name".tar.gz "$name"-source.tar.xz > "$name.sha256" && ls -l "$name"*)
