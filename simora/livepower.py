# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Power in a live session: the board switched off and on, and the robustness check of simora/stress.py run in it.

The world around the board stays through a power cut: a held button, a knob, a voltage on a pin. LiveInputs puts all of it on
the engine through `world()`, so that the next engine gets it again.
"""
from .stress import Stress


class Stopped(Exception):
    """The user stopped the session while a check ran."""


class _Watched:
    """The run as Stress uses it, moved by the session, so that the page shows everything that happens."""
    def __init__(self, session):
        self._s = session

    def __getattr__(self, name):
        return getattr(self._s.run, name)

    def advance(self, seconds: float):
        s = self._s
        end = s.run.vt + seconds
        while s.run.vt < end - 1e-9:
            if s.stop_event.is_set():
                raise Stopped
            s.one_slice()

    def power_cycle(self):
        self._s.cut_power()

    def supply(self, volts: float):
        self._s.set_supply(volts)


class LivePower:
    SETTLE_S = 8.0   # how long an app has to reach its normal work after power-up, in the check

    def world(self, key, how: str, *args):
        """An input from outside the board: to the engine now, and to the engine after a power cut."""
        getattr(self.run.engine, how)(*args)
        self._world[key] = (how, args)
        if how == "analog" and args[0] in self._follows:   # a value ends the signal on that pin (simora/livefeed.py)
            self._follows = {p: s for p, s in self._follows.items() if p != args[0]}

    def set_supply(self, volts: float):
        self.world("VDD", "supply", "VDD", volts)
        self.emit({"t": "supply", "vt": round(self.run.vt, 3), "volts": volts})

    def cut_power(self):
        """The board loses its power and gets it back at once (Run.power_cycle)."""
        r = self.run
        r.power_cycle()
        r.rt0 = None
        self._pin_n = self._probe_pn = len(r.pin_events)
        self._capture = None
        self._enc_at = {}
        for q in self._enc_queue.values():
            q.clear()
        for tach in self._tach.values():
            tach.update(next=None, level=1, half=0.0)
        self._power_up_outputs()
        self.emit({"t": "power", "vt": round(r.vt, 3)})
        for how, args in list(self._world.values()):
            if how == "follow":   # it began in the session's time, the engine counts from its own start
                args = (*args[:2], args[2] - r.t0)
            getattr(r.engine, how)(*args)
            if how == "drive":   # the page's level of that pin; by: nobody did it now
                self.emit({"t": "drive", "vt": round(r.vt, 3), "pin": args[0], "level": args[1], "by": "power"})
        for chips in (self._keypads, self._shiftins, self._amuxes):   # what the user set on them shows again
            for name, chip in chips.items():
                self.emit({"t": "part", "vt": round(r.vt, 3), "name": name, "state": chip.state()})

    def stress(self, window: float = 4.0):
        """Runs the check in this session; `stress` messages carry each trial and then the result."""
        self.inputs.put(("stress", max(2.0, min(20.0, float(window)))))

    def _run_stress(self, window: float):
        r = self.run
        r.realtime = False   # as fast as the computer can
        try:
            check = Stress(_Watched(self), window, say=lambda what: self.emit({"t": "stress", "vt": round(r.vt, 3), "state": "running", "what": what}),
                           settle=self.SETTLE_S)
            for part in check.parts():   # what the user unplugged is plugged in for this
                check.fault(part, "none")
            volts = self._world.get("VDD", ("", ("", self.vdd)))[1][1]   # what the user has the supply at
            if volts != self.vdd:
                self.set_supply(self.vdd)
            check.say("the app starts, and shows its normal work")
            check.run.power_cycle()
            check.run.advance(check.settle)
            self.stress_result = check.all()
        except Stopped:
            self.stress_result = {"result": "error", "error": "the session was stopped"}
        except Exception as e:   # who waits for the result must hear it
            self.stress_result = {"result": "error", "error": str(e) or type(e).__name__}
        finally:
            r.realtime, r.rt0 = True, None
            self._battery_again()   # the unplugged parts were no part of the app's rhythm
        self.emit({"t": "stress", "vt": round(r.vt, 3), "state": "done", **self.stress_result})
