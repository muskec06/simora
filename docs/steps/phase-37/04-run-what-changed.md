# Phase 37 / 04 — Run only the scenarios whose firmware changed

Replaces the draft's stage 3 (`affected` by surface). A build is the better witness: a change in `Spi::transfer` of the M032 left timer and weather
byte for byte the same and changed net_http; a comment changed none (2026-12-30).

**To do** (simora)
- First measure how a full Actions run divides into building and running, per platform. If running is under a third, stop here and write it down.
- Key of a pair: hash of the flash images, scenario, twin, board file, simora/, models/ and engine version. checks/verino_examples.py skips a pair whose key
  passed before and prints `same`; the summary counts them apart, never as run.
- ESP-IDF images carry build time and version: `CONFIG_APP_REPRODUCIBLE_BUILD` in the examples, checked by building twice.
- Actions keep the keys in a cache of the branch; a phase gate and a run without names always run everything.

**Done when:** a change in one backend function runs only the pairs whose image changed, a change in a model or in simora/ runs all; both shown by tests; the saving is measured.
