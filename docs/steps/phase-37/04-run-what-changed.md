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

**Result (2026-12-30): stopped at the measurement, no pair is skipped.** Full scenario set of 86081ac on Actions, 8 parts, JOBS=3, 1149 pairs ok:

| Engine | Pairs | Builds (one at a time) | Runs (up to 3 at once) |
| --- | --- | --- | --- |
| QEMU | 258 | 18061 s | 3179 s |
| esp-emulator | 91 | 6380 s | 1321 s |
| Renode | 800 | 5547 s | 20299 s |
| All | 1149 | 29988 s | 24799 s |

The parts took 34090 s in all; a build went on in 88 % of that, so skipping every run would save at most about 12 %. The hash needs the build first.
By work alone runs are 45 %, but they go on beside the builds. Exception: Renode only, where runs are most of the work; those runs are short as they are.
The time is in the ESP-IDF builds: 307 of them at about 79 s, 24400 s together. Two builds of one ESP32-C3 example differ only in build time, ELF hash and the
closing checksum, so a key would not need `CONFIG_APP_REPRODUCIBLE_BUILD`.
