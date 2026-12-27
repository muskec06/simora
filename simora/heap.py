# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Whether the memory that the unchanged firmware takes from the heap comes back (phase 29/02), read from the chip's RAM between two slices.

    ESP-IDF        `registered_heaps`: each region's own record of its size and its free bytes
    newlib-nano    malloc() of the STM32, nRF52840 and i.MX RT builds: what sbrk() has given out less the chunks on the free list
Another allocator (the large newlib, FreeRTOS' heap_1 to heap_5) is not known: no report.

One value says nothing, buffers come and go. The time after the start is cut into PARTS equal parts; memory is lost when the low point of each part is above the
one before it (`lasting` has the exception). A buffer that is taken once and kept lifts one part only. What is lost less than once a part is not seen: run longer.
"""
import struct
from pathlib import Path
from statistics import median

from .elfsym import objects
from .stacks import Ram

NAMES = ("registered_heaps", "__malloc_free_list", "__malloc_sbrk_start", "heap_end", "__sbrk_heap_end")
FROM_S, EVERY_S, UNASKED_S = 2.0, 0.25, 1.0   # a sample costs 4 to 12 ms: fewer when the scenario does not ask
PARTS, LEAST, MOST = 5, 4, 2400   # LEAST: samples a part needs; MOST: beyond it every second sample goes
CHUNKS, REGIONS = 4096, 32


def _nano(ram: Ram, syms: dict) -> int | None:
    start, end = ram.word(syms["__malloc_sbrk_start"][0]), ram.word((syms.get("heap_end") or syms["__sbrk_heap_end"])[0])
    if not start:
        return 0
    if end < start:
        return None
    free, chunk, last = 0, ram.word(syms["__malloc_free_list"][0]), 0
    for _ in range(CHUNKS):
        if not chunk:
            return end - start - free
        if not max(start, last + 1) <= chunk < end:   # the list is in the order of addresses
            return None
        size, following = struct.unpack("<iI", ram.bytes(chunk, 8))
        if size <= 0:
            return None
        free, chunk, last = free + size, following, chunk
    return None


def _idf(ram: Ram, syms: dict) -> int | None:
    used, at = 0, ram.word(syms["registered_heaps"][0])
    for _ in range(REGIONS):
        if not at:
            break
        words = struct.unpack("<12I", ram.bytes(at, 48))
        start, end = words[3:5]   # after three words of capabilities
        i = next((i for i in range(5, 11) if words[i] == start), None)   # the region's record is at its start; before it a lock, then the next region
        if i is None:
            if start < end and not any(words[5:9]):   # registered, not in use
                at = 0
                continue
            return None
        _, free, _, size = struct.unpack("<4I", ram.bytes(start, 16))
        if not free <= size <= end - start:
            return None
        used, at = used + size - free, words[i + 1]
    return used


class Heap:
    """Samples the bytes in use while the run goes on."""

    def __init__(self, firmware: Path, want: dict | None, since: float = FROM_S):
        elf = Path(firmware).with_suffix(".elf")
        self.want, self.since, self.every, self.t0, self.next, self.seen = want, since, EVERY_S if want else UNASKED_S, 0.0, since, []
        try:
            self.syms = objects(elf, NAMES) if elf.is_file() else {}
        except ValueError:   # no ELF file; the engine says so
            self.syms = {}
        self.read = _idf if "registered_heaps" in self.syms else _nano if {"__malloc_free_list", "__malloc_sbrk_start"} <= set(self.syms) and \
            {"heap_end", "__sbrk_heap_end"} & set(self.syms) else None

    def sample(self, engine, vt: float, t0: float = 0.0):
        """After each slice; t0: when the power came, a new start begins again."""
        if t0 != self.t0:
            self.t0, self.next, self.seen = t0, t0 + self.since, []
        if not self.read or vt < self.next or not hasattr(engine, "memory"):
            return
        self.next = vt + self.every
        try:
            used = self.read(Ram(engine.memory), self.syms)
        except (ValueError, struct.error):
            used = None
        if used is not None:   # None: malloc() was at work just now, or it is another layout
            self.seen.append((vt, used))
        if len(self.seen) > MOST:
            self.seen, self.every = self.seen[::2], self.every * 2

    def report(self) -> dict | None:
        """{"in_use", "most", "lost_per_hour", "over_s"}, bytes; None: not known, or too short a run."""
        if len(self.seen) < PARTS * LEAST:
            return None
        first, last = self.seen[0][0], self.seen[-1][0]
        each = (last - first) / PARTS
        parts = [[] for _ in range(PARTS)]
        for at, used in self.seen:
            parts[min(PARTS - 1, int((at - first) / each))].append(used)
        if min(map(len, parts)) < LEAST:
            return None
        rises, usual = lasting([sorted(p) for p in parts])
        rate = sum(r if r <= 1.5 * usual else usual for r in rises) / (each * len(rises)) if rises else 0.0   # a large rise: a buffer that is kept, once
        return {"in_use": self.seen[-1][1], "most": max(u for _, u in self.seen), "lost_per_hour": round(rate * 3600), "over_s": round(last - first, 2)}


def lasting(parts: list) -> tuple:
    """(what each part, a sorted list of samples, has more than the one before, the usual step), or ([], 0) where nothing stays. The low points tell the
    smallest loss, but a sample taken by chance between two buffers spoils them: then the medians must all rise, and the low points by more than the
    buffers that come and go, with the largest step (a buffer that is kept, once) left out."""
    def steps(line):
        return [b - a for a, b in zip(line, line[1:])]
    low, mid = steps([p[len(p) // 10] for p in parts]), steps([p[len(p) // 2] for p in parts])
    if min(low) > 0:
        return low, median(low)
    swing = median(p[-1 - len(p) // 10] - p[len(p) // 10] for p in parts)
    return (mid, median(mid)) if min(mid) > 0 and sum(low) - max(low) > swing else ([], 0)


def judge(want: dict, got: dict | None) -> str:
    if not got:
        return "the heap cannot be read (docs/limits.md says where it can), or the run ends too soon after `from`"
    if got["lost_per_hour"] > want["max_lost_per_hour"]:
        return (f"the heap loses {got['lost_per_hour']} bytes an hour, the scenario allows {want['max_lost_per_hour']}: memory in use kept growing for "
                f"{got['over_s']:g} s, to {got['in_use']} bytes")
    return ""
