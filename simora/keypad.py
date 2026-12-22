# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Key matrix (membrane keypad) as a gpio part (plan S3-09g): 4 rows and 4 columns (`layout: 4x4`, keys
123A 456B 789C *0#D) or 4 rows and 3 columns (`layout: 4x3`, keys 123 456 789 *0#). A pressed key joins its row
and column, so a line the firmware drives low pulls the other end low; the other lines stay at the firmware's
pull-ups. The engines play that (QEMU patch 0006 `kp_update`, PinParts.cs `ArmKeypad`), in either scan direction:
rows driven one at a time and columns read with pull-ups (the usual way), or the reverse. This keeps which keys
the user holds. Not modelled: contact bounce, ghosting through three pressed keys, diodes.
"""
LAYOUTS = {"4x4": ("123A", "456B", "789C", "*0#D"), "4x3": ("123", "456", "789", "*0#")}
DEFAULTS = {"layout": "4x4"}


def params(p: dict | None) -> dict:
    return {**DEFAULTS, **(p or {})}


def check(p: dict) -> str | None:
    if p["layout"] not in LAYOUTS:
        return f"layout must be one of {', '.join(LAYOUTS)}"
    return None


def roles(p: dict) -> dict:
    """Rows r1..r4 are driven by the firmware, columns c1..c4 (or c1..c3) read with the pins' pull-ups (so never an
    input-only pin without one: Verino's solver role input_pull)."""
    rows = LAYOUTS[params(p)["layout"]]
    return {**{f"r{i + 1}": "out" for i in range(len(rows))}, **{f"c{j + 1}": "in_pull" for j in range(len(rows[0]))}}


KINDS = {"keypad": roles({})}   # the 4x4 pins; roles() for the layout a part names


class Keypad:
    def __init__(self, p: dict | None = None):
        self.p = params(p)
        self.rows = LAYOUTS[self.p["layout"]]
        self.held = set()

    def keys(self) -> str:
        return "".join(self.rows)

    def set(self, key: str, value: float):
        if key not in self.keys():
            raise KeyError(f"keypad keys are {' '.join(self.keys())}")
        (self.held.add if value else self.held.discard)(key)

    def mask(self) -> int:
        """Bit r * columns + c for each held key, as the engines take it."""
        nc = len(self.rows[0])
        return sum(1 << (r * nc + c) for r, row in enumerate(self.rows) for c, k in enumerate(row) if k in self.held)

    def state(self) -> dict:
        return {"held": "".join(k for k in self.keys() if k in self.held)}
