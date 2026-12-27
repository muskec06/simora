# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Addresses of symbols in a 32-bit little-endian ELF file, without a toolchain."""
import struct
from pathlib import Path

RADIO = {"esp_wifi_start": "Wi-Fi", "esp_bt_controller_enable": "Bluetooth"}


def symbols(path: Path, names) -> dict:
    """{name: address} for those of the names that the firmware has (a stripped file has none)."""
    return {name: at for name, (at, _) in objects(path, names).items()}


def functions(path: Path) -> list:
    """[{"name", "at", "size", "file", "local"}]: the functions with a size; `file` is the source's name as the compiler wrote it, known for local ones.
    In an object file every function has it."""
    data = Path(path).read_bytes()
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError(f"{path}: not a 32-bit little-endian ELF file")
    kind, machine = struct.unpack_from("<HH", data, 0x10)
    at, = struct.unpack_from("<I", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x2E)
    sections = [struct.unpack_from("<10I", data, at + i * size) for i in range(count)]
    out = []
    for _, sort, _, _, offset, length, link, _, _, entry in sections:
        if sort != 2:   # SHT_SYMTAB
            continue
        strings, file = sections[link][4], ""
        for i in range(offset, offset + length, entry):
            name, value, long_, info, _, section = struct.unpack_from("<IIIBBH", data, i)
            if info & 15 not in (2, 4):   # STT_FUNC, STT_FILE
                continue
            text = data[strings + name:data.index(b"\0", strings + name)].decode(errors="replace")
            if info & 15 == 4:
                file = text
            elif section and long_:
                local = info >> 4 == 0
                out.append({"name": text, "at": value & ~1 if machine == 40 else value, "size": long_, "file": file if local or kind == 1 else "", "local": local})   # EM_ARM: Thumb
    return out


def objects(path: Path, names) -> dict:
    """{name: (address, size)} for those of the names that the firmware has; a static of a function ("heap_end.0") counts as its name."""
    data = Path(path).read_bytes()
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError(f"{path}: not a 32-bit little-endian ELF file")
    want, out = {n.encode(): n for n in names}, {}
    at, = struct.unpack_from("<I", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x2E)
    sections = [struct.unpack_from("<10I", data, at + i * size) for i in range(count)]
    for _, kind, _, _, offset, length, link, _, _, entry in sections:
        if kind != 2:   # SHT_SYMTAB
            continue
        strings = sections[link][4]
        for i in range(offset, offset + length, entry):
            name, value, length_, _, _, section = struct.unpack_from("<IIIBBH", data, i)
            start = strings + name
            text = data[start:data.index(b"\0", start)]
            if text not in want:
                head, _, number = text.rpartition(b".")
                text = head if number.isdigit() else text
            if section and text in want:
                out[want[text]] = (value, length_)
    return out


def _code(path: Path):
    """(machine, a function that reads n bytes of the program at an address)."""
    data = Path(path).read_bytes()
    at, = struct.unpack_from("<I", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x2E)
    sections = [struct.unpack_from("<10I", data, at + i * size) for i in range(count)]
    held = [(s[3], s[3] + s[5], s[4]) for s in sections if s[1] == 1 and s[2] & 4]   # SHT_PROGBITS, SHF_EXECINSTR

    def read(at: int, n: int) -> bytes:
        return next((data[off + at - lo:off + min(at + n, hi) - lo] for lo, hi, off in held if lo <= at < hi), b"")
    return struct.unpack_from("<H", data, 0x12)[0], read


ARM, XTENSA, RISCV = 40, 94, 243


def conditional(path: Path, spans: list) -> set:
    """Addresses of Thumb's IT instructions and of those that they make conditional: these are passed whether or not they take effect."""
    machine, read = _code(path)
    out = set()
    for lo, hi in spans if machine == ARM else ():
        code = read(lo, hi - lo)
        i = left = 0
        while i + 2 <= len(code):
            op, = struct.unpack_from("<H", code, i)
            if left:
                out.add(lo + i)
                left -= 1
            elif op >> 8 == 0xBF and op & 15:
                out.add(lo + i)
                left = 4 - (op & 15 & -(op & 15)).bit_length() + 1
            i += 4 if op >> 11 in (0b11101, 0b11110, 0b11111) else 2
    return out


def jumps(path: Path, addresses) -> set:
    """Those of the addresses with a jump or a return that is always taken: what two paths share stands elsewhere, and a compiler tells the line at one of them."""
    machine, read = _code(path)
    out = set()
    for at in addresses:
        b = read(at, 4).ljust(4, b"\0")
        half, word = struct.unpack("<H", b[:2])[0], struct.unpack("<I", b)[0]
        if machine == ARM:   # b, bx, pop {pc}, b.w, pop.w {pc}
            high = word >> 16
            jump = half >> 11 == 0b11100 or half & 0xFF87 == 0x4700 or half >> 8 == 0xBD or half >> 11 == 0b11110 and high & 0xD000 == 0x9000 or half == 0xE8BD and high >> 15
        elif machine == RISCV:   # c.j, c.jr, jal x0, jalr x0
            jump = half & 0xE003 == 0xA001 or half & 0xF07F == 0x8002 and half & 0xF80 or word & 0xFFF == 0x06F or word & 0xFFF == 0x067
        elif machine == XTENSA:   # j, ret.n, retw.n, ret, retw, jx
            jump = b[0] & 0x3F == 0x06 or half in (0xF00D, 0xF01D) or word & 0xFFFFFF in (0x80, 0x90) or word & 0xFFF0FF == 0xA0
        else:
            jump = False
        if jump:
            out.add(at)
    return out


def radio_note(firmware: Path, engine: str) -> str:
    """What to tell about a firmware that has a radio driver of ESP-IDF linked in and runs on an engine without a radio, else ""."""
    try:
        there = symbols(firmware, RADIO) if engine == "qemu" else {}
    except (ValueError, OSError):
        return ""
    if not there:
        return ""
    return (f"the firmware has {' and '.join(kind for name, kind in RADIO.items() if name in there)} and QEMU has no radio: it stops or restarts where the driver "
            "starts. `engine: esp-emu` runs it unchanged (docs/network.md)")
