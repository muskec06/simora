# Phase 38 / 01 — ESP-IDF builds that keep what they compiled

A full scenario run spends 24400 s in 307 ESP-IDF builds (37/04); nearly all of each is the framework, compiled again for every example.

**Measured before the plan** (esp32c3, this container, 4 cores, 2026-12-30)
- PlatformIO's `build_cache_dir` alone: the same example again 33 s instead of 73; another example 80 s, 17 of 1036 objects found, because the project's path is in every command.
- One folder for all examples alone: nothing saved, PlatformIO empties the build folder when platformio.ini changes.
- Both together: analog 75 s, then weather 35 s, modbus 36 s, watchdog 35 s; 2 to 4 files compiled, cache 177 MB for one chip and configuration.

**To do** (simora)
- checks/verino_examples.py builds the ESP-IDF environments of Verino's examples in one folder (examples copied in, `../..` leads to Verino) with a cache folder beside
  it; the images go back to the example's own .pio/build, so the scenarios stay as they are. sdkconfig.<env> goes when the defaults change.
- The cache has a limit in size; it is keyed by content, never trusted by name. Parts of a run on Actions that share a chip and configuration sit together (scripts/parts.py) if that saves more.
- Also the same for spikes with a platformio.ini of their own, if their paths allow it.

**Done when:** images of six examples on three chips equal those of a normal build but for paths, build time and hashes; a changed header of Verino and a changed sdkconfig.defaults both
reach the image (tests); the scenario jobs of a full run are measured before and after.
**Out of scope:** skipping scenarios (T-058), STM32 builds (7 s each).

**Result (2026-12-31): built, measured, dropped (T-059).** The code is in the branch's history (a23b358, 60c19de); nothing of it stays.

| Full scenario set, 8 jobs | Builds of ESP boards | All 8 jobs | ESP builds at the first run's machine speed |
| --- | --- | --- | --- |
| as today (run 52826266852) | 19887 s | 27691 s | 19700 s |
| one folder and a cache | 21257 s, 1 of 1149 pairs failed | 31745 s | 16600 s |
| the same, only objects kept, app macros moved, kinds gathered | 19535 s, 1149 pairs ok | 27859 s | 16400 s |

Machine speed: the median of the same Renode runs in both. So 17 % off the ESP builds, about 12 % off the whole, not the half that three examples of one kind had promised:
about 140 of the 296 builds are the first of their kind (board, sdkconfig, macros) in their job, and 24 more go through `simora build`.
A warm build took about 24 s on Actions, a first one 65 s.
What it would cost: PlatformIO's cache also gave back the linker script of another configuration. console/esp32c6 failed loudly by luck; an image with a wrong layout could have passed unseen.
