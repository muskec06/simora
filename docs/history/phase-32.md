# Phase 32 — Installation in one command

## Handoff notes

### phase-32/01 — done (2c2502d, 9360302)
- scripts/qemu-pack.sh packs the patched QEMU with its libraries, licences and source (14 MB, 44 MB unpacked); checks/qemu_pack.sh tries it in clean containers.
- The flash image is put together by qemu.py itself, byte for byte as esptool did (60 builds, five chips): no esptool is needed to run.
- Proven on Actions (qemu-pack.yml, job `try`): Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; three chips, pairs, no compiler.

(02 to 04: docs/STATUS.md while they are among the last three.)

## Steps

| Step | Commit |
| --- | --- |
| 01 engines without a compiler | 2c2502d, 9360302 |
| 02 one command | f234ae9, 156aa48 |
| 03a arm64 and Windows | c95dc74 |
| 03b macOS | 2b223e0 |
| 04 gate | 2648500 |
