# Phase 30 / 02 — Lines, and a file that other tools read

**Goal:** the same by source line, in a format that CI services and editors show.

**To do**
- Lines from the ELF file's debug information; which builds have it (PlatformIO's release build, the workbench's). A new dependency only with a licence from CLAUDE.md.
- `simora run --lcov FILE`, or one merged file for a folder of scenarios.
- Compare with gcov on a native build of the same source: where the two differ, the reason goes to docs/limits.md (inlining, optimised code).

**Done when:** the lines of the spike's app agree with gcov's, or each difference is explained.

**Out of scope:** branch coverage, MC/DC; no claim of a certified tool.
