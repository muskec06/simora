# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Parts behind a TCA9548A I2C switch (models/tca9548a.py).

The engines attach one bridge per bus address, so every part behind a switch is served through a Router at its
address: it passes each transfer to the parts whose channel is connected now. None connected: nothing
acknowledges (the bridge's "A" and "S" answer NACK). Two connected at the same address answer together, as on
the wire: writes reach both, a read is the AND of their bytes (open-drain SDA). A part keeps its own model
(inputs, lines, displays) and gets a ChildPart in the runner's parts, with its own bus trace.
"""
from .numicro import hand_bus


class Router:
    def __init__(self, address: int, children: list):
        """children: (name, model, mux model, channel)."""
        self.address, self.children = address, children
        self.name = "+".join(c[0] for c in children)
        self._now = 0.0
        self.signals = {}   # the parts have their own

    @property
    def now(self):
        return self._now

    @now.setter
    def now(self, t):   # the bridge sets the time of each bus event: the parts keep their datasheet timing
        self._now = t
        for _, m, _, _ in self.children:
            m.now = max(m.now, t)
            if m.signals:
                m.follow()

    def selected(self) -> list:
        return [(n, m) for n, m, mux, ch in self.children if mux.active >> ch & 1]

    def i2c_write_nack(self) -> bool:
        sel = self.selected()
        return not sel or all(m.i2c_write_nack() for _, m in sel)

    @property
    def i2c_refused(self) -> bytes:
        return next((m.i2c_refused for _, m in self.selected() if m.i2c_refused), b"")

    def i2c_read_nack(self) -> bool:
        sel = self.selected()
        return not sel or all(m.i2c_read_nack() for _, m in sel)

    def i2c_write(self, data: bytes):
        for _, m in self.selected():
            m.i2c_write(data)

    def i2c_read(self, count: int) -> bytes:
        out = bytes([0xFF]) * count   # released SDA reads 1
        for _, m in self.selected():
            out = bytes(a & b for a, b in zip(out, m.i2c_read(count)))
        return out

    def i2c_stop(self):
        for _, m in self.selected():
            m.i2c_stop()

    def reset(self):
        for _, m, _, _ in self.children:
            m.reset()


class ChildPart:
    """One part behind the switch, as the runner sees a bus part: its model, the server's lock, its own trace."""
    def __init__(self, name, model, server):
        self.name, self.model, self.server = name, model, server
        self.lock, self.address, self.port, self.trace = server.lock, server.address, server.port, []

    def set_input(self, name, value):
        with self.lock:
            self.model.set_input(name, value)

    def close(self):   # the first of the server's parts to close stops it
        if not getattr(self.server, "closed", False):
            self.server.closed = True
            self.server.close()


def serve(parts: list, models: dict, clock, server_cls) -> dict:
    """parts: the board's I2C parts that name a mux; returns name -> ChildPart (one server per bus address)."""
    groups = {}
    for p in parts:
        groups.setdefault((hand_bus(p), p["address"]), []).append(p)
    out = {}
    for (bus, address), ps in groups.items():
        router = Router(address, [(p["name"], models[p["name"]], models[p["mux"]["part"]], p["mux"]["channel"])
                                  for p in ps])
        srv = server_cls(router, address, clock)
        kids = {p["name"]: ChildPart(p["name"], models[p["name"]], srv) for p in ps}

        def log(line, kids=kids, router=router, srv=srv):   # into the trace of the parts that took part
            at = srv.clock()
            names = [n for n, _ in router.selected()] or list(kids)
            for n in names:
                kids[n].trace.append((at, line))
        srv.log = log
        out.update(kids)
    return out
