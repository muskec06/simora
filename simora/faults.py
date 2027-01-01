# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Bus parts that fail while the firmware runs: the scenario step `fault: {<part>: unplugged | noisy | stuck | stretching | none}`.

The fault sits between the engine's bridge and the part's model, so every engine and every I2C or SPI model has it.

unplugged  The cable is out: nothing acknowledges the part's I2C address, reads get FFh (released SDA, pulled-up MISO), writes are lost, its
           output lines go to their level after power-up. Its power is gone too: registers and RAM start from reset, EEPROM, flash
           and what a battery backs stay.
none       Plugged in again (after "unplugged" the part starts from power-up), or the disturbance ends.
stuck      An I2C part holds SDA low: its master was reset in the middle of a read, and it waits for the clocks of the byte it was
           sending. Nobody gets the bus until SCL has seen nine pulses, or the power goes. Boards that Renode runs (engines/I2cHold.cs); on a bus that the firmware
           drives by hand those of QEMU too.
stretching An I2C part keeps SCL low, as one does that stretches the clock, or hangs, until "none" or the power goes. No clock frees the bus: on the chip's
           own unit a START waits, with the unit's own time-out where it has one that is modelled; by hand the firmware has to stop waiting. Not on esp-emulator.
           With {mode: stretching, after_bytes: n} it lets its address and n bytes of a transfer through first, and with `for: 3ms` it goes on after that time and
           does it again in its next transfer, as parts do that need time for an answer. Only on the units of the boards that Renode runs.
noisy      One bit of every I2C read and of the second byte of every SPI frame arrives inverted, the next bit each time.
"""
from .numicro import on_i2c

MODES = ("none", "unplugged", "noisy", "stuck", "stretching")
HOLD = {"stuck": 1, "stretching": 2}   # the line: SDA, SCL


def can_fail(part: dict) -> bool:
    """Whether a part of a board or session file sits on an I2C or SPI bus (the i.MX RT calls them lpi2c and lpspi)."""
    return str(part.get("bus", "")).startswith(("i2c", "lpi2c", "spi", "qspi", "lpspi", "usci"))


def can_hold(part: dict) -> bool:
    """An I2C part; which engine can show it: holds()."""
    return on_i2c(part)


def holds(part: dict, engine: str) -> tuple:
    """The lines' faults that the engine can show on the part's bus (docs/limits.md)."""
    by_hand = part.get("bus") == "i2c" and "pins" in part
    return () if not can_hold(part) else ("stuck", "stretching") if engine == "renode" or by_hand and engine == "qemu" else ("stretching",) if engine == "qemu" else ()


def mode_of(fault) -> str:
    return fault["mode"] if isinstance(fault, dict) else fault


def text(fault) -> str:
    """A fault for people: stretching after 2 bytes for 3ms"""
    if not isinstance(fault, dict):
        return str(fault)
    return fault["mode"] + f" after {fault.get('after_bytes', 0)} bytes" + (f" for {fault['for']}" if "for" in fault else "")


def fail(run, part: str, fault) -> None:
    """The fault of a part on a board that runs: its model's, and for a held bus the engine's."""
    mode = mode_of(fault)
    old = getattr(run.models[part], "fault", "none")
    entry = next(p for p in run.board["parts"] if p["name"] == part)
    if mode in HOLD and not can_hold(entry):
        raise ValueError(f"{part} is not on an I2C bus: only an I2C part can hold its line")
    if entry.get("bus") == "i2c":
        if mode in HOLD or old in HOLD:
            run.engine.hold_wires(entry["pins"], HOLD.get(mode, 0))
    elif mode in HOLD or old in HOLD:   # "stuck" once more: it holds the line again, though the firmware had freed it
        from .runutil import seconds
        within = (int(entry["address"]), fault.get("after_bytes", 0), round(seconds(fault.get("for", 0)) * 1e6)) if isinstance(fault, dict) else ()
        run.engine.hold_bus(entry["bus"], HOLD.get(mode, 0), **({"within": within} if within else {}))
    with run.parts[part].lock:
        set_fault(run.models[part], mode)


def set_fault(model, mode: str) -> None:
    """Puts the model into the mode; the caller holds the lock of the part's bus."""
    if mode not in MODES:
        raise ValueError(f"fault {mode!r}: one of {', '.join(MODES)}")
    old = getattr(model, "fault", "none")
    if mode == old:
        return
    for name in _SHADOWS:
        model.__dict__.pop(name, None)   # the class's own methods again
    if "unplugged" in (mode, old):
        model.power_cycle()
    model.fault = mode
    if mode in ("unplugged", "noisy"):
        for name, fn in (_unplugged() if mode == "unplugged" else _noisy(model)).items():
            if hasattr(type(model), name):
                setattr(model, name, fn)


_SHADOWS = ("i2c_write", "i2c_read", "i2c_stop", "i2c_write_nack", "i2c_read_nack", "spi_select", "spi_exchange", "spi_deselect", "tick")


def _unplugged() -> dict:
    return {"i2c_write": lambda data: None, "i2c_read": lambda count: b"\xff" * count, "i2c_stop": lambda: None,
            "i2c_write_nack": lambda: True, "i2c_read_nack": lambda: True, "spi_select": lambda: None,
            "spi_exchange": lambda byte: 0xFF, "spi_deselect": lambda: None, "tick": lambda: None}


def _noisy(model) -> dict:
    cls, state = type(model), {"n": 0, "at": 0}

    def i2c_read(count):
        data = bytearray(cls.i2c_read(model, count))
        if data:
            bit = state["n"] % (8 * len(data))
            data[bit // 8] ^= 1 << bit % 8
            state["n"] += 1
        return bytes(data)

    def spi_select():
        state["at"] = 0
        return cls.spi_select(model)

    def spi_exchange(byte):
        out = cls.spi_exchange(model, byte) & 0xFF
        state["at"] += 1
        if state["at"] == 2:
            out ^= 1 << state["n"] % 8
            state["n"] += 1
        return out
    return {"i2c_read": i2c_read, "spi_select": spi_select, "spi_exchange": spi_exchange}
