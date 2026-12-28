# Phase 32 — Installation in one command

## Handoff notes

### phase-32/01 — done (2c2502d, 9360302)
- scripts/qemu-pack.sh packs the patched QEMU with its libraries, licences and source (14 MB, 44 MB unpacked); checks/qemu_pack.sh tries it in clean containers.
- The flash image is put together by qemu.py itself, byte for byte as esptool did (60 builds, five chips): no esptool is needed to run.
- Proven on Actions (qemu-pack.yml, job `try`): Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; three chips, pairs, no compiler.

### phase-32/02 — done (f234ae9, 156aa48)
- simora/install.py: `engine(var)` (variable, then cache folder), `missing(var)`, `setup`, `doctor`, `qemu_pack`; `QEMU_PACK` holds the pack's name with the hash of the patches (a test compares it).
- `scripts/wheel.sh OUT`: the wheel, 1.1 MB, from the files git knows; proof.json holds the evidence, `simora.data()` finds models and schemas. Not in it: QEMU patches, tests, eval tasks, Verino.
- scripts/setup.sh and scripts/env.sh find the same places; `SIMORA_QEMU_PACK=<folder>` spares the QEMU build.
- Next step will use: `checks/wheel_setup.sh WHEEL PACK [image]` (Actions: qemu-pack.yml, job `wheel`). Run: `simora doctor`
- Clean containers (Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; run 52316987624): setup 1 to 3 s (75 MB to download), first `simora init` 75 s (PlatformIO fetches its tools, 2.1 GB on disk), run 3 s, the twin fails.
- Found there: Python 3.10.12 refuses links that Renode's archive has; Fedora reaches the package by a link (lib64) and shared C# text was left out.
- Open: where the wheel and the archive are served (owner); arm64 not packed yet.

(03 and 04: docs/STATUS.md while they are among the last three.)

## Steps

| Step | Commit |
| --- | --- |
| 01 engines without a compiler | 2c2502d, 9360302 |
| 02 one command | f234ae9, 156aa48 |
| 03a arm64 and Windows | c95dc74 |
| 03b macOS | 2b223e0 |
| 04 gate | 2648500 |

### phase-32/03a — done (c95dc74), 03b — done (2b223e0)
- arm64 Linux: pack, containers and the three commands are green (qemu-pack.yml, matrix). WSL2 on Actions' Windows: the three commands, and the page opens from Windows (run 52333670998); at first it did not, because
  `<environment>/bin/simora` did not find the PlatformIO beside it (install.py `platformio()`).
- Mac (macOS 15, Apple chip): the three commands with both projects, Homebrew moved away; install.py `unpack_dmg`, scripts/qemu-pack.sh packs with its libraries inside. Run: other-computers.yml
- Open: no simulated Wi-Fi on a Mac (netns.py says so); gdbwait.py's netstat was not tried on one. A Mac job often waits long for a free computer.
