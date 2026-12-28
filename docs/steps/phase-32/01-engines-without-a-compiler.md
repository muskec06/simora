# Phase 32 / 01 — Engines without a compiler

**Goal:** a new computer gets the patched QEMU without building it. Today `scripts/setup.sh engines` installs a compiler and builds 1.9 GB for two programs of 66 MB each.

**To do**
- A script that makes one archive of both programs and the ROM files they read: stripped, with the libraries that a plain Linux lacks (`ldd`), found beside the program. The archive's name carries
  the QEMU tag and the hash of the patches.
- Beside it the source that belongs to it (GPL-2.0: Espressif's tag, Simora's patches, the build script); a line in NOTICE.md.
- Measure: size, and one scenario with its twin per chip (ESP32, S3, C3) in clean containers of Ubuntu 22.04 and 24.04, Debian 12 and Fedora. Actions builds and tries it.

**Done when:** the archive from Actions runs the three pairs in each container, where no compiler and no QEMU package is installed.

**Out of scope:** publishing the archive (the owner decides where it is served, 02 takes it from a folder or an address). esp-emulator is never packed (T-023).
