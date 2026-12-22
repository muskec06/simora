# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Analog multiplexers on the workbench (plan S3-10d): TI CD74HC4067 (16 channels, S0..S3) and the 74HC4051
(8 channels, S0..S2). The firmware drives the select pins; the channel they name connects its C pin (Y on the
4051) to the common SIG pin (Z), which goes to one ADC input. The voltages on the channels are the part's
inputs: part_input input "c0".."c15" (volts, 0..vref), or "all" for every channel at once.

The engines switch SIG on the select write itself (QEMU amux_update, Renode PinParts.cs ArmAmux), so a firmware
that selects and reads at once gets the new channel. Not modelled: on-resistance and the time the input needs to
settle, EN (taken as tied to GND: enabled), break-before-make.
"""
KINDS = {"amux16": {"s0": "out", "s1": "out", "s2": "out", "s3": "out", "sig": "adc"},
         "amux8": {"s0": "out", "s1": "out", "s2": "out", "sig": "adc"}}
NAMES = {"amux16": "CD74HC4067", "amux8": "74HC4051"}
VREF = 3.3


class Amux:
    def __init__(self, kind: str, params: dict | None = None):
        self.kind = kind
        self.n = 16 if kind == "amux16" else 8
        self.volts = [0.0] * self.n

    def inputs(self) -> list:
        return [f"c{i}" for i in range(self.n)] + ["all"]

    def set(self, what: str, value: float):
        v = round(max(0.0, min(VREF, float(value))), 4)
        what = str(what).lower()
        if what == "all":
            self.volts = [v] * self.n
        else:
            self.volts[int(what[1:])] = v

    def sel_roles(self) -> list:
        return [f"s{i}" for i in range(4 if self.kind == "amux16" else 3)]

    def state(self) -> dict:
        return {"chip": NAMES[self.kind], "volts": list(self.volts)}
