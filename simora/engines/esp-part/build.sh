#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds pins.wasm (a few KB, kept in the repository) from pins.c; needs clang and wasm-ld. pins.sha256 names the source
# it was built from: tests/test_esp_part.py fails when pins.c changed without a build.
cd "$(dirname "$0")" || exit 1
clang --target=wasm32 -O2 -Wall -Wextra -Werror -fno-builtin -nostdlib -Wl,--no-entry -Wl,--strip-all -o pins.wasm pins.c && sha256sum pins.c > pins.sha256
