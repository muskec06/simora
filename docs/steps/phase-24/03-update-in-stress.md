# Phase 24 / 03 — Settings and updates in `simora stress`

**Goal:** one command also finds these two faults.

**To do**
- `simora stress` reads the wear of its runs and fails an app whose sector would not last a year.
- Power cuts at the moment of a flash write (known from 01), not only at fixed times: settings must be the old or the new ones, never lost.

**Done when:** checks/stress_kinds.py has an app of each kind that must fail, and its good version passes.

**Out of scope:** the network side of an update.
