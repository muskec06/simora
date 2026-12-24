# Phase 19 / 03 — RAM is not zero at power-up

**Goal:** an app that reads a variable nobody set is found.

**To do**
- RAM filled with a fixed pseudo-random pattern at power-up (option `ram: random`, a seed in the report), also after a power cut; on in `simora stress`.
- A spike that keeps a counter in a section without start value and trusts it, with a good twin that checks a magic number.
- Engines that load data into RAM with the ELF (i.MX RT, RAM link) fill before that.

**Done when:** the pair behaves on Renode boards; QEMU and esp-emulator work or are written down in docs/limits.md.

**Out of scope:** RAM that keeps part of its content over a short power cut.
