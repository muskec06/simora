# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How deep the stacks of the running session went and whether its heap comes back (a part of live.LiveSession): simora/stacks.py and simora/heap.py,
about once a device second."""
import time

from .stacks import narrow

EVERY_S = 1.0
SHARE = 0.05         # of the session's time, at most, for reading the RAM
HEAP_FROM_S = 30.0   # a loss counts when it shows over this long, and again over twice as long


class LiveMemory:
    memory_now = None   # the last `memory` message

    def _memory_setup(self):
        self._memory_at, self._heap_at, self._heap_lost, self._memory_t0 = EVERY_S, HEAP_FROM_S, False, 0.0

    def _memory_changes(self):
        r = self.run
        if r.t0 != self._memory_t0:   # a power cut: the memory is new
            self._memory_setup()
            self._memory_t0, self._memory_at = r.t0, r.t0 + EVERY_S
        if r.vt < self._memory_at:
            return
        t = time.monotonic()
        stacks, heap = r.stacks(), r.heap.report()
        self._memory_at = r.vt + max(EVERY_S, (time.monotonic() - t) / SHARE)
        if not stacks and not heap:
            return
        m = {**({"stacks": stacks} if stacks else {}), **({"heap": heap} if heap else {})}
        changed = {k: v for k, v in (self.memory_now or {}).items() if k not in ("t", "vt")} != m
        self.memory_now = {"t": "memory", "vt": round(r.vt, 3), **m}
        if changed:
            self.emit(self.memory_now)
        for s, text in narrow(stacks):
            self._say_once(("stack", s["stack"], s["left"] == 0), text)
        if heap and heap["over_s"] >= self._heap_at:
            lost, self._heap_at = heap["lost_per_hour"] > 0, 2 * heap["over_s"]
            if lost and self._heap_lost:
                self._say_once("heap", f"memory does not come back: about {heap['lost_per_hour']} bytes an hour, {heap['in_use']} bytes in use now. Look for a buffer that is taken "
                                       "with malloc() or new again and again and not freed on every path")
            self._heap_lost = lost

    def _say_once(self, key, text: str):
        if key not in self._notes:
            self._notes.add(key)
            self.emit({"t": "note", "vt": round(self.run.vt, 3), "text": text})
