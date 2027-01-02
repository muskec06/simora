# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How deep each stack of the unchanged firmware went (phase 29/01), read from the chip's RAM between two slices.

    tasks       FreeRTOS fills a new task's stack with 0xA5 (ESP-IDF always, others with the high-water mark or the overflow check switched on). Its lists lead
                to every living task; what is no longer 0xA5 was used. The size is known where the kernel records the stack's end.
    main        STM32, nRF52840, i.MX RT: the stack of main(), or of start-up and interrupts under FreeRTOS. RAM holds a known pattern at power-up
                (engines/RamFill.cs); the lowest changed address above the static data is the deepest use.
    interrupts  the ESP32 family's own interrupt stack, one a core: zero until used

A frame that reserves bytes and never writes them is seen only by what lies below it, so the depth is a lower bound. A task that has ended is gone.
"""
import struct
from functools import lru_cache
from pathlib import Path

from .elfsym import objects

FILL = 0xA5
PAGE = 0x1000
NAME_AT, NAME_LEN, STACK_AT, MOST_TASKS = 52, 16, 48, 64   # tskTCB: top, two list items of 20 bytes, priority, stack, name
LISTS = ("pxReadyTasksLists", "xDelayedTaskList1", "xDelayedTaskList2", "xPendingReadyList", "xSuspendedTaskList")
LIST_SIZE = 20
MOST_STACK, OVER = 1 << 20, 1 << 12   # a stack that ran over: its pointer is below its start
NEAR = 256   # bytes: an interrupt or a task switch puts up to 204 on a Cortex-M4's stack (exception frame with FPU 104, the other registers 100)
NAMES = (*LISTS, "pxCurrentTCB", "pxCurrentTCBs", "_estack", "__StackTop", "__StackLimit", "_end", "end", "__bss_end__", "xIsrStack", "port_IntStack", "heap_end", "__sbrk_heap_end")


class Ram:
    """Reads through the engine, a page once."""

    def __init__(self, read):
        self.read, self.pages = read, {}

    def bytes(self, at: int, n: int) -> bytes:
        out = b""
        while n > 0:
            page = at & ~(PAGE - 1)
            if page not in self.pages:
                self.pages[page] = self.read(page, PAGE)
            part = self.pages[page][at - page:at - page + n]
            if not part:
                raise ValueError(f"no memory at {at:#x}")
            out, at, n = out + part, at + len(part), n - len(part)
        return out

    def word(self, at: int) -> int:
        return struct.unpack("<I", self.bytes(at, 4))[0]


def untouched(ram: Ram, at: int, end: int, fill: int) -> int:
    """Bytes from `at` up that still hold the fill."""
    n = 0
    while at + n < end:
        part = ram.bytes(at + n, min(256, end - at - n))
        rest = part.lstrip(bytes([fill]))
        n += len(part) - len(rest)
        if rest:
            break
    return n


def _tcbs(ram: Ram, syms: dict) -> list:
    found = []
    for name in LISTS:
        if name not in syms:
            continue
        at, size = syms[name]
        for head in range(at, at + max(size, LIST_SIZE), LIST_SIZE):
            count, end, item = ram.word(head), head + 8, ram.word(head + 12)
            for _ in range(min(count, MOST_TASKS)):
                if item == end or not item:
                    break
                found.append(ram.word(item + 12))   # pvOwner
                item = ram.word(item + 4)
    for name in ("pxCurrentTCB", "pxCurrentTCBs"):
        if name in syms:
            at, size = syms[name]
            found += [ram.word(a) for a in range(at, at + max(size, 4), 4)]
    return [t for t in dict.fromkeys(found) if t]


def _task(ram: Ram, tcb: int) -> dict | None:
    head = ram.bytes(tcb, NAME_AT + NAME_LEN + 12)
    top, stack = struct.unpack_from("<I", head)[0], struct.unpack_from("<I", head, STACK_AT)[0]
    name = head[NAME_AT:NAME_AT + NAME_LEN].split(b"\0")[0]
    if not name.isascii() or not name.decode().isprintable() or not stack or not -OVER < top - stack < MOST_STACK:   # another layout: nothing is guessed
        return None
    size = 0
    for v in struct.unpack_from("<2I", head, NAME_AT + NAME_LEN):   # one core: the end; two cores: the core, then the end
        if max(top, stack + 1) <= v < stack + MOST_STACK:
            size = (v - stack) // 16 * 16 + 16   # the recorded end is the highest aligned word inside
            break
    left = untouched(ram, stack, stack + size if size else top, FILL)
    return {"stack": name.decode() or f"task at {tcb:#x}", "left": left, **({"size": size, "used": size - left} if size else {})}


@lru_cache(maxsize=8)
def _symbols(elf: Path, _changed: int) -> dict:
    return objects(elf, NAMES)


def look(firmware: Path, engine) -> list | None:
    """[{"stack", "left", "size", "used"}], least left first; None: this engine or firmware does not let it be read."""
    elf = Path(firmware).with_suffix(".elf")
    if not hasattr(engine, "memory") or not elf.is_file():
        return None
    try:
        syms = _symbols(elf, elf.stat().st_mtime_ns)
    except ValueError:   # no ELF file
        return None
    ram, out = Ram(engine.memory), []
    top = syms.get("_estack") or syms.get("__StackTop")
    if top and hasattr(engine, "lowest_used"):
        ends = [syms[n] for n in ("_end", "end", "__bss_end__") if n in syms]
        limit = max(ends, default=None)
        if not ends or limit[0] >= top[0]:   # Microchip's _end is that of the RAM, and below its stack lies .noinit; elsewhere __StackLimit only reserves
            limit = syms.get("__StackLimit")
        if limit:
            taken = syms.get("heap_end") or syms.get("__sbrk_heap_end")   # malloc() grows from the static data towards the stack
            low, high = max(limit[0], ram.word(taken[0]) if taken and taken[1] == 4 else 0) + 3 & ~3, top[0]
            deepest = engine.lowest_used(low, high)
            out.append({"stack": "main", "left": deepest - low, "size": high - low, "used": high - deepest})
    if "pxReadyTasksLists" in syms:
        out += [t for t in (_task(ram, tcb) for tcb in _tcbs(ram, syms)) if t]
    for name in ("xIsrStack", "port_IntStack"):
        if name in syms and syms[name][1]:
            at, size = syms[name]
            cores = max(1, syms.get("pxCurrentTCBs", (0, 4))[1] // 4)
            for core in range(cores):
                each = size // cores
                left = untouched(ram, at + core * each, at + (core + 1) * each, 0)
                out.append({"stack": "interrupts" + (f" of core {core}" if cores > 1 else ""), "left": left, "size": each, "used": each - left})
    return sorted(out, key=lambda s: s["left"]) or None


def narrow(stacks: list | None) -> list:
    """[(stack, what to tell the user)] for the stacks that ran over, or have less left than an interrupt may need."""
    out = []
    for s in stacks or []:
        if s["left"] == 0:
            out.append((s, f"the stack of {s['stack']} ran over{' its ' + str(s['size']) + ' bytes' if 'size' in s else ''}: what lies beside it in RAM may be overwritten. "
                           "Make it larger, or keep large buffers elsewhere"))
        elif s["left"] < NEAR:
            out.append((s, f"the stack of {s['stack']} is nearly full: {s['left']} bytes were left{' of ' + str(s['size']) if 'size' in s else ''} at its deepest, and an interrupt "
                           "at that moment can need more than 200. Make it larger"))
    return out


def judge(want: dict, stacks: list | None) -> str:
    """The scenario's `stacks` against what was seen: "" or what is wrong."""
    if not stacks:
        return "this engine or firmware does not let the stacks be read (an ELF file with symbols is needed)"
    names = {s["stack"] for s in stacks}
    if gone := [n for n in want.get("of", ()) if n not in names]:
        return f"no stack of {', '.join(gone)}: the run has {', '.join(sorted(names))}"
    return "; ".join(f"the stack of {s['stack']} had {s['left']} bytes left at its deepest" + (f" of {s['size']}" if "size" in s else "") + f", the scenario asks for {want['min_left']}"
                     for s in stacks if s["left"] < want["min_left"] and s["stack"] in want.get("of", names))
