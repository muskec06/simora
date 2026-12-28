#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# The ready-made QEMU (scripts/qemu-pack.sh) in clean containers: python3 and pip are installed, no compiler and no QEMU package. One scenario per chip and its twin.
#   checks/qemu_pack.sh ARCHIVE.tar.gz [image ...]     needs docker and spikes/own built (pio run -e arduino_esp32 -e arduino_esp32s3 -e arduino_esp32c3)
set -uo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
if [ "$1" = inside ]; then
  { if command -v apt-get; then apt-get update -qq && apt-get install -y -qq --no-install-recommends python3 python3-pip; else dnf install -y -q python3 python3-pip tar gzip; fi
    python3 -m pip install -q pyyaml jsonschema websockets || python3 -m pip install -q --break-system-packages pyyaml jsonschema websockets; } >/tmp/install.log 2>&1 \
    || { tail -5 /tmp/install.log; echo "FAIL packages"; exit 1; }
  for p in cc gcc clang ninja qemu-system-xtensa; do if command -v $p; then echo "FAIL $p is there: this container proves nothing"; exit 1; fi; done
  mkdir /opt/q && tar xzf /pack.tar.gz -C /opt/q --strip-components=1 && cp -r /simora /work && cd /work || exit 1
  export QEMU_XTENSA=/opt/q/bin/qemu-system-xtensa QEMU_RISCV32=/opt/q/bin/qemu-system-riscv32
  bad=0
  for e in arduino_esp32 arduino_esp32s3 arduino_esp32c3; do
    for twin in "" -fail; do
      python3 -m simora run "spikes/own/sim/scenario-$e$twin.yaml" > /tmp/run.log 2>&1; rc=$?
      if [ $rc = $([ -z "$twin" ]; echo $?) ]; then echo "ok   $e$twin"; else bad=1; echo "FAIL $e$twin: exit code $rc"; tail -5 /tmp/run.log; fi
    done
  done
  exit $bad
fi
pack="$(realpath "$1")"; shift
[ $# -gt 0 ] || set -- ubuntu:22.04 ubuntu:24.04 debian:12 fedora:42
rc=0
for image in "$@"; do
  echo "== $image"
  docker run --rm -v "$pack:/pack.tar.gz:ro" -v "$here:/simora:ro" "$image" bash /simora/checks/qemu_pack.sh inside || rc=1
done
exit $rc
