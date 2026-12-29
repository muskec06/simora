# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Paths for simora commands run by hand; source it: . scripts/env.sh   Values already set are kept.
_simora="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
_cache="${XDG_CACHE_HOME:-$HOME/.cache}/simora"
[ -d "$_simora/.venv" ] && PATH="$_simora/.venv/bin:$PATH"
_default() { eval "[ -n \"\${$1:-}\" ]" || { [ -e "$2" ] && export "$1=$2"; }; return 0; }
_default VERINO_DIR "$_simora/../verino"
_default VERINO_DRIVERS_DIR "$_simora/../verino-drivers"
for _v in "RENODE renode/renode" "QEMU_XTENSA qemu/build/qemu-system-xtensa" "QEMU_XTENSA qemu-pack/bin/qemu-system-xtensa" \
          "QEMU_RISCV32 qemu/build-riscv/qemu-system-riscv32" "QEMU_RISCV32 qemu-pack/bin/qemu-system-riscv32" "ESP_EMU esp-emu/esp-emu"; do   # as simora/install.py finds them
  _default "${_v%% *}" "$_cache/${_v#* }"; done
export PATH PYTHONPATH="$_simora" PLATFORMIO_SETTING_ENABLE_TELEMETRY="${PLATFORMIO_SETTING_ENABLE_TELEMETRY:-no}"
unset _simora _cache _v; unset -f _default
