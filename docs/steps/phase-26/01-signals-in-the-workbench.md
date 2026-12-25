# Phase 26 / 01 — Signals in the workbench

**Goal:** a person gives a sensor or an ADC pin a signal with the mouse: tones, noise, or a file dropped on the page.

**Known:** simora/signals.py does the work for scenarios (25/03, 25/04); the workbench has only sliders, and shows an ADC pin with a signal as its mean.

**To do**
- The input panel: value or signal; height, frequency, offset, noise; a CSV with its samples per second. The same check as in a scenario (`Signal.span` against the input's range).
- The live protocol, the MCP tools and the assistant's tools take the same signal.
- "Save as scenario" keeps it. The plotter shows what the firmware read beside what the signal was.

**Done when:** a tone set in the browser is measured by an app on one QEMU and one Renode board with the height that was set; a signal outside the range is refused with a sentence.

**Out of scope:** esp-emulator's ADC pins (refused); drawing a signal by hand.
