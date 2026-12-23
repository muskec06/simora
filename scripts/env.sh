# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Paths for simora commands run by hand; source it: . scripts/env.sh   Values already set are kept.
_simora="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
_cache="${XDG_CACHE_HOME:-$HOME/.cache}/simora"
[ -d "$_simora/.venv" ] && PATH="$_simora/.venv/bin:$PATH"
_default() { eval "[ -n \"\${$1:-}\" ]" || { [ -e "$2" ] && export "$1=$2"; }; return 0; }
_default VERINO_DIR "$_simora/../verino"
_default VERINO_DRIVERS_DIR "$_simora/../verino-drivers"
_default RENODE "$_cache/renode/renode"
_default QEMU_XTENSA "$_cache/qemu/build/qemu-system-xtensa"
_default QEMU_RISCV32 "$_cache/qemu/build-riscv/qemu-system-riscv32"
_default ESP_EMU "$_cache/esp-emu/esp-emu"
export PATH PYTHONPATH="$_simora"
unset _simora _cache; unset -f _default
