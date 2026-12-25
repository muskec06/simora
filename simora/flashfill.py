# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The life of the flash from what a firmware writes, for one that saves too rarely to be seen erasing (phase 26/02).

A store that goes round in its area erases it once for each time it filled it, so with the area's size and the bytes that it uses up:

    life = endurance x size of the store / (erased bytes used up per second)

Counted in pictures of the flash taken during the run: a block of 16 bytes that was erased (all 0xFF) and no longer is. What is written over used bytes
(state bits) uses nothing up. As with erases (simora/flashwear.py) the first save only starts the clock, and a pace needs three.
The size: on the ESP32 family the partition the bytes went into, from the image's own table (NVS goes round in all its pages but one); elsewhere the scenario's `flash_store`.
"""
from .flashwear import MIN_ERASES, YEAR_S, endurance

BLOCK, UNIT, FF = 16, 1024, b"\xff"
APP, NVS, PAGE = 0, (1, 2), 4096     # ESP-IDF partition type of programs; type and subtype of NVS; the ESP32 family's erase unit


def partitions(image: bytes) -> list:
    """[(offset, size, type, subtype, label)] of an ESP32 flash image; the table is at 0x8000 or, behind a large bootloader, up to 0x10000."""
    for at in range(0x8000, 0x10001, PAGE):
        out = []
        while image[at:at + 2] == b"\xaa\x50":
            e = image[at:at + 32]
            out.append((int.from_bytes(e[4:8], "little"), int.from_bytes(e[8:12], "little"), e[2], e[3], e[12:28].rstrip(b"\0").decode(errors="replace")))
            at += 32
        if out:
            return out
    return []


def _used(data: bytes) -> int:
    return sum(data[i:i + BLOCK] != FF * BLOCK for i in range(0, len(data), BLOCK)) * BLOCK


def used_up(old: bytes, new: bytes) -> list:
    """[(offset of the unit, erased bytes that were used up)] between two pictures. A unit where a bit rose was erased in between: what was still free
    in it counts as used before, what is no longer free as used since."""
    out = []
    for at in range(0, len(new), UNIT):
        a, b = old[at:at + UNIT], new[at:at + UNIT]
        if a == b:
            continue
        x, y = int.from_bytes(a, "little"), int.from_bytes(b, "little")
        if y & ~x:
            n = (len(a) - _used(a) if any(a) else 0) + _used(b)   # Renode's flash holds zeros until its first erase
        else:
            n = _used(b) - _used(a)
        if n:
            out.append((at, n))
    return out


class FlashFill:
    def __init__(self, board: dict, store: int | None = None):
        self.cycles, self.store, self.esp = endurance(board), store, board.get("engine") in ("qemu", "esp-emu")
        self.last, self.stores, self.next = {}, {}, 0.0   # address -> picture; store -> [size, bytes, saves, bytes of the first, first at, last at]

    def due(self, vt: float) -> bool:
        return vt >= self.next

    def sample(self, vt: float, pictures: dict):
        """pictures: {address: the flash's bytes from there}"""
        self.next = vt + max(1.0, vt / 32)
        for base, new in pictures.items():
            old, self.last[base] = self.last.get(base), new
            if old is None or old == new:
                continue
            table, now = [p for p in partitions(new) if p[2] != APP] if self.esp else [], {}
            for at, n in used_up(old, new):
                size, name = next(((s - PAGE if (t, sub) == NVS else s, label) for o, s, t, sub, label in table if o <= at < o + s), (None, None)) if self.esp else (self.store, "store")
                if name:
                    now[name] = (size, now.get(name, (0, 0))[1] + n)
            for name, (size, n) in now.items():
                s = self.stores.setdefault(name, [size, 0, 0, n, vt, vt])
                s[1], s[2], s[5] = s[1] + n, s[2] + 1, vt

    def life(self, now: float) -> dict | None:
        """{"store", "size", "bytes_per_day", "life_years"} of the store that wears out first."""
        found = []
        for name, (size, total, saves, first, start, end) in self.stores.items():
            if size and saves >= MIN_ERASES and total > first:
                found.append(self._life(name, size, (total - first) / max(end - start, (now - end) * (saves - 1))))
        return min(found, key=lambda f: f["life_years"], default=None)

    def whole_run(self, now: float) -> dict | None:
        """The same from the first and the last picture alone (esp-emulator writes its flash when it ends): what the start wrote counts too, so the
        store lasts at least that long. None when the store may have gone round unseen."""
        found = [self._life(name, size, total / now) for name, (size, total, *_) in self.stores.items() if size and total <= size - 2 * PAGE]
        return min(found, key=lambda f: f["life_years"]) if found and len(found) == len(self.stores) else None

    def _life(self, name: str, size: int, rate: float) -> dict:
        return {"store": name, "size": size, "bytes_per_day": round(rate * 86400), "life_years": float(f"{self.cycles * size / rate / YEAR_S:.3g}")}
