# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Stack depth from RAM (simora/stacks.py) on a made-up kernel: lists, control blocks and stacks at known places."""
import struct

import pytest

from simora import stacks

BASE = 0x20000000
READY, CURRENT = BASE + 0x100, BASE + 0x80
SYMS = {"pxReadyTasksLists": (READY, 40), "xSuspendedTaskList": (READY + 40, 20), "pxCurrentTCB": (CURRENT, 4), "_end": (BASE + 0x3001, 0), "_estack": (BASE + 0x8000, 0)}


class Engine:
    def __init__(self):
        self.ram = bytearray(0x8000)

    def memory(self, at, n):
        return bytes(self.ram[at - BASE:at - BASE + n])

    def lowest_used(self, low, high):
        return high - 200

    def put(self, at, *words):
        struct.pack_into(f"<{len(words)}I", self.ram, at - BASE, *words)

    def task(self, tcb, name, stack, size, used, end=True, following=None):
        """Its list item points to `following` (an item, or the list's end)."""
        self.put(tcb, stack + size - used, 0, following, 0, tcb, 0)
        self.put(tcb + 48, stack)
        self.ram[tcb - BASE + 52:tcb - BASE + 68] = name.encode().ljust(16, b"\0")
        if end:
            self.put(tcb + 68, stack + size - 8)
        self.ram[stack - BASE:stack - BASE + size] = b"\xa5" * (size - used) + b"\x11" * used


@pytest.fixture
def look(monkeypatch, tmp_path):
    e = Engine()
    a, b = BASE + 0x400, BASE + 0x500
    e.put(READY, 2, 0, 0xFFFFFFFF, a + 4, 0)              # two tasks in the first list
    e.task(a, "app", BASE + 0x1000, 0x800, 300, following=b + 4)
    e.task(b, "deep", BASE + 0x2000, 0x400, 0x400, end=False, following=READY + 8)
    e.put(READY + 20, 0, 0, 0xFFFFFFFF, READY + 28, 0)    # an empty one
    e.put(READY + 40, 0, 0, 0xFFFFFFFF, READY + 48, 0)
    e.put(CURRENT, a)
    (tmp_path / "f.elf").write_bytes(b"")
    monkeypatch.setattr(stacks, "objects", lambda path, names: SYMS)
    return lambda: {s["stack"]: s for s in stacks.look(tmp_path / "f.elf", e)}


def test_every_task_of_the_lists_once_and_mains_stack(look):
    assert look() == {"deep": {"stack": "deep", "left": 0}, "app": {"stack": "app", "left": 0x800 - 300, "size": 0x800, "used": 300},
                      "main": {"stack": "main", "left": 0x5000 - 4 - 200, "size": 0x5000 - 4, "used": 200}}


def test_mains_stack_of_microchips_linker_script(look, monkeypatch):   # _end is the end of the RAM; .noinit ends where the stack begins
    top = SYMS["_estack"][0]
    monkeypatch.setattr(stacks, "objects", lambda path, names: {**SYMS, "_end": (top, 0), "__bss_end__": (BASE + 0x3001, 0), "__StackLimit": (top - 0x1000, 0)})
    stacks._symbols.cache_clear()
    assert look()["main"] == {"stack": "main", "left": 0x1000 - 200, "size": 0x1000, "used": 200}
    stacks._symbols.cache_clear()


def test_least_left_first_and_the_verdict_names_the_stack(look):
    seen = list(look().values())
    assert [s["left"] for s in seen] == sorted(s["left"] for s in seen)
    assert "deep had 0 bytes left" in stacks.judge({"min_left": 100}, seen) and "app" not in stacks.judge({"min_left": 100}, seen)
    assert not stacks.judge({"min_left": 100, "of": ["app", "main"]}, seen)
    assert "no stack of net" in stacks.judge({"min_left": 1, "of": ["net"]}, seen)


def test_nothing_is_guessed(tmp_path):
    assert stacks.look(tmp_path / "f.elf", Engine()) is None        # no ELF file
    (tmp_path / "f.elf").write_bytes(b"")
    assert stacks.look(tmp_path / "f.elf", object()) is None        # esp-emulator: its RAM cannot be read
    e = Engine()
    e.put(BASE + 0x400 + 48, BASE + 0x1000)                         # a stack pointer below the stack: another layout
    assert stacks._task(stacks.Ram(e.memory), BASE + 0x400) is None
    assert "ELF" in stacks.judge({"min_left": 1}, None)
