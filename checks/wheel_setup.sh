#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# The first minutes on a new computer (docs/start.md), in clean containers without a compiler: the wheel, `simora setup`, `simora init` in a PlatformIO project
# (spikes/own-arduino: Adafruit's BME280 library on a BlackPill and an ESP32-C3). Prints the seconds and the size of each part.
#   checks/wheel_setup.sh WHEEL FOLDER_WITH_THE_QEMU_ARCHIVE [image ...]     needs docker; `here` in place of images: on this computer, in an empty home folder
set -uo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
if [ "$1" = inside ]; then
  { if command -v apt-get; then apt-get update -qq && apt-get install -y -qq --no-install-recommends python3 python3-venv ca-certificates; else dnf install -y -q python3; fi; } >/tmp/install.log 2>&1 \
    || { tail -5 /tmp/install.log; echo "FAIL packages"; exit 1; }
  if command -v cc || command -v gcc; then echo "FAIL a compiler is there: this container proves nothing"; exit 1; fi
  inside=(/wheel/*.whl /pack /project /root)
fi
if [ "$1" = inside ] || [ "${3:-}" = here ]; then   # here: on this computer, in a home folder of its own (a Mac)
  if [ "$1" != inside ]; then
    at=$(mktemp -d); mkdir -p "$at/project"; cp -r "$here/spikes/own-arduino/platformio.ini" "$here/spikes/own-arduino/src" "$at/project/"
    inside=("$(realpath "$1")" "$(realpath "$2")" "$at/project" "$at"); export HOME="$at"
  fi
  wheel=${inside[0]} pack=${inside[1]} home=${inside[3]}
  [ "$home" = /root ] && cp -r /project /root/project
  cd "$home/project" && python3 -m venv "$home/v" && . "$home/v/bin/activate" || exit 1
  log=$(mktemp)
  step() { local t=$SECONDS name=$1; shift; "$@" > "$log" 2>&1 || { tail -25 "$log"; echo "FAIL $name"; exit 1; }; echo "ok   $name: $((SECONDS - t)) s"; }
  simora_missing() { local said; said=$(simora doctor) && return 1; grep -q '^missing  RENODE' <<<"$said"; }   # it ends with 1
  step "pip install the wheel" pip install -q --disable-pip-version-check "$wheel"
  step "simora doctor says that Renode is missing" simora_missing
  step "simora setup" simora setup --qemu "$pack"
  step "pip install platformio" pip install -q --disable-pip-version-check platformio
  for e in blackpill_f411ce esp32c3; do   # Renode, QEMU
    step "simora init -e $e, with PlatformIO's first build" simora init -e $e
    grep -E "pass|fail" "$log"
    step "simora run" simora run sim/scenario-$e.yaml
    simora run sim/scenario-$e-fail.yaml > /tmp/twin.log 2>&1; [ $? = 1 ] && echo "ok   the twin fails" || { tail -5 /tmp/twin.log; echo "FAIL the twin"; exit 1; }
  done
  du -sh "$home"/.cache/simora/* "$home/.platformio" "$home/v" | sed 's/^/     /'
  exit 0
fi
wheel="$(realpath "$1")" pack="$(realpath "$2")"; shift 2
[ $# -gt 0 ] || set -- ubuntu:22.04 ubuntu:24.04 debian:12 fedora:42
project=$(mktemp -d); trap 'rm -rf "$project"' EXIT
(cd "$here/spikes/own-arduino" && git ls-files . | grep -v '^sim/' | tar -cf - -T -) | tar -xf - -C "$project"
rc=0
for image in "$@"; do
  echo "== $image"
  docker run --rm -v "$wheel:/wheel/$(basename "$wheel"):ro" -v "$pack:/pack:ro" -v "$project:/project:ro" -v "$here/checks/wheel_setup.sh:/check.sh:ro" "$image" bash /check.sh inside || rc=1
done
exit $rc
