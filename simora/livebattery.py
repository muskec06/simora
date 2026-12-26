# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What empties the battery of the running session (a part of live.LiveSession): simora/battery.py's estimate, once a device second."""
from .battery import Battery, chip_of

SETTLE_S = 2.0   # the start of the firmware is no part of its rhythm
EVERY_S = 1.0


class LiveBattery:
    battery_now = None   # the last `battery` message

    def _battery_setup(self):
        """Before the engine starts: the models count their charge from then on."""
        r = self.run
        self._battery_at = 0.0
        if r.board.get("engine") == "esp-emu":
            self._battery_why = "this board's simulator does not tell when the chip idles or sleeps"
        elif not chip_of(r.board):
            self._battery_why = "no data sheet currents for this chip yet"
        else:
            self._battery_why = ""
            r.battery = r.battery or Battery({}, r.board, SETTLE_S)

    def battery(self):
        """The average starts again from now (the user changed something)."""
        self.inputs.put(("battery",))

    def _battery_again(self):
        if self.run.battery:
            self.run.battery.since, self.run.battery.start = self.run.vt, None
        self._battery_at = 0.0
        self.battery_now = None

    def _battery_changes(self):
        r = self.run
        if r.vt < self._battery_at:
            return
        self._battery_at = r.vt + EVERY_S
        if self._battery_why:
            self._battery_at = float("inf")
            e = {"unknown": self._battery_why}
        elif not (e := r.battery.report(r.power, r.engine, r.models, r.vt)):
            return
        self.battery_now = {"t": "battery", "vt": round(r.vt, 3), **e}
        self.emit(self.battery_now)
