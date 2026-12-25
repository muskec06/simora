# Phase 26 / 03 — Interrupted updates in the workbench

**Goal:** a person sees in the workbench what an update over the air does when it is interrupted.

**Known:** spikes/update and `cut_at`, `flip`, `times` of the HTTP service exist for scenarios (24/02).

**To do**
- The workbench serves the app's new build as an update; buttons: power off in the download, damaged byte, server stops.
- It says which version runs after each, and whether the app went back to the old one.
- The assistant has the same as a tool.

**Done when:** the three interruptions behave as in spikes/update on the ESP32-C3 and S3, started from the browser.

**Out of scope:** updates over Bluetooth; signed images.
