# Phase 32 / 03b — macOS on Apple silicon

**Goal:** the same three commands on a Mac, or the reason why not.

**To do**
- .github/workflows/other-computers.yml: Renode's own .dmg and QEMU built with Homebrew, one pair each; mend what breaks.
- If both run: a QEMU pack for macOS (its libraries inside), Renode out of the .dmg in simora/install.py, the check of 02 on a Mac.
- What only Linux has: Wi-Fi of esp-emulator (engines/netns.py), waiting for a debugger (engines/gdbwait.py reads /proc). Say so instead of failing oddly.

**Done when:** docs/start.md says what works on a Mac, with a run behind it.

**Out of scope:** Intel Macs (Renode has no release for them), signing and notarising (owner: needs an Apple account).
