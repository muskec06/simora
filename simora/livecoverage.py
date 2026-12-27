# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which functions and lines of the app the running session has not reached yet (a part of live.LiveSession): simora/coverage.py, about once a device second."""
import time

EVERY_S = 1.0
SHARE = 0.02   # of the session's time, at most, for asking the engine


class LiveCoverage:
    coverage_now = None       # the last `coverage` message
    _coverage_at = 0.0
    _coverage_ended = False   # another version of the app runs (simora/liveupdate.py): its code lies elsewhere

    def coverage_on(self, source_root):
        """Before the session starts; source_root: the folder in which the firmware was built."""
        self.run.sc["coverage"], self.run.source_root = {}, source_root

    def _coverage_changes(self, now: bool = False):
        r = self.run
        c = getattr(r, "coverage", None)
        if not c or self._coverage_ended or (r.vt < self._coverage_at and not now):
            return
        t = time.monotonic()
        m = c.report(r.engine)
        self._coverage_at = r.vt + max(EVERY_S, (time.monotonic() - t) / SHARE)
        if {k: v for k, v in (self.coverage_now or {}).items() if k not in ("t", "vt")} != m:
            self.coverage_now = {"t": "coverage", "vt": round(r.vt, 3), **m}
            self.emit(self.coverage_now)

    def _coverage_ends(self, version: int):
        """An update runs from now on: what was seen until here is of the version that was built with the marks."""
        if getattr(self.run, "coverage", None) and not self._coverage_ended:
            self._coverage_changes(now=True)
            self._coverage_ended = True
            if self.coverage_now:
                self.coverage_now = {**self.coverage_now, "vt": round(self.run.vt, 3), "ended": version}
                self.emit(self.coverage_now)
