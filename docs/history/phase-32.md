# Phase 32 — Installation in one command

## Handoff notes

### phase-32/01 — done (2c2502d, 9360302)
- scripts/qemu-pack.sh packs the patched QEMU with its libraries, licences and source (14 MB, 44 MB unpacked); checks/qemu_pack.sh tries it in clean containers.
- The flash image is put together by qemu.py itself, byte for byte as esptool did (60 builds, five chips): no esptool is needed to run.
- Proven on Actions (qemu-pack.yml, job `try`): Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; three chips, pairs, no compiler.

## Steps

While the phase is active: docs/STATUS.md
