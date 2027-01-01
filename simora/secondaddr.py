# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Parts that answer on a second I2C address: a memory's device ID (7Ch, reserved by the I2C specification), the magnetometer
inside an MPU-9250 (0Ch, while the part connects it to the bus). A model names them in SECOND. The engines attach one bridge per
bus address, so each gets an entry of its own beside the board's parts; the parts of one bus that share such an address answer
together, as on the wire. A part of the scenario that stands at the address itself goes first. Not behind a TCA9548A."""
from .numicro import hand_bus, on_i2c


class Second:
    """The model side of one second address, as a ModelServer uses it."""
    i2c_refused = b""

    def __init__(self, address: int, models: list):
        self.address, self.models = address, models
        self.strict = models[0].strict
        self.signals, self._now = {}, 0.0   # the parts have their own

    @property
    def now(self):
        return self._now

    @now.setter
    def now(self, t):
        self._now = t
        for m in self.models:
            m.now = max(m.now, t)
            if m.signals:
                m.follow()

    def there(self) -> list:
        return [m for m in self.models if not m.second_nack(self.address)]

    def i2c_read_nack(self) -> bool:
        return not self.there()

    i2c_write_nack = i2c_read_nack

    def i2c_write(self, data: bytes):
        for m in self.there():
            m.second_write(self.address, data)

    def i2c_read(self, count: int) -> bytes:
        out = b"\xff" * count
        for m in self.there():
            out = bytes(a & b for a, b in zip(out, m.second_read(self.address, count)))
        return out

    def i2c_stop(self):
        pass


def serve(board: dict, models: dict, parts: dict, clock, server_cls) -> dict:
    """The servers of the second addresses: (bus, address) -> ModelServer, its name that of the first part with "_at_<address>"."""
    groups, taken = {}, {(hand_bus(p), p["address"]) for p in board.get("parts", []) if "address" in p and p["bus"] != "pin"}
    for p in board.get("parts", []):
        if p["bus"] == "pin" or not on_i2c(p) or p.get("mux"):
            continue
        models[p["name"]].i2c_address = p["address"]
        for address in models[p["name"]].SECOND:
            if (hand_bus(p), address) not in taken:
                groups.setdefault((hand_bus(p), address), []).append(p)
    out = {}
    for (bus, address), ps in groups.items():
        srv = server_cls(Second(address, [models[p["name"]] for p in ps]), address, clock)
        srv.lock, srv.entry = parts[ps[0]["name"]].lock, dict({k: ps[0][k] for k in ("bus", "pins") if k in ps[0]}, name=f"{ps[0]['name']}_at_{address:02x}", address=address)
        out[srv.entry["name"]] = srv
    return out
