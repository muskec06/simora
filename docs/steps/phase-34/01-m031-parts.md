# Phase 34 / 01 — The M031s that shops have

**Goal:** a firmware for a small M031 does not pass by a unit or a pin that this part lacks.

**Why:** the owner asked which Nuvoton chips a Turkish distributor (Özdisan) has most of. By what the search engines saw in its pages (December 2026, undated, the numbers differ
between pages): M031SD2AE, M031FC1AE, M031EB0AE, M031FB0AE. Until now every M031 and M032 had all units of the biggest one.

**To do**
- Units and pins of all 38 parts from the manual (chapters 3.2 and 4.1), by a script; both chapters have to agree.
- A missing unit loses what is written and the failure names it; the check refuses its bus and its pins in a scenario.
- PlatformIO boards for the four; the owner's application on each, with its twin.

**Out of scope:** new families (8051: N76E003, MS51; Cortex-M23: M263, M2351; NUC029).
