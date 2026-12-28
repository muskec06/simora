# Phase 32 / 03a — Linux on arm64, Windows through WSL2

**Goal:** the three commands of 02 work unchanged on an arm64 Linux and inside WSL2 on Windows.

**To do**
- arm64: the QEMU pack built there, Renode's arm64 release with its hash, the same clean containers.
- Windows: the same check inside WSL2 on Actions' Windows; the live page opened from Windows' side. `simora setup` on Windows itself says that WSL2 is the way.
- docs/start.md says for each system what was run and what was not.

**Done when:** qemu-pack.yml is green with its arm64 and WSL2 jobs.
