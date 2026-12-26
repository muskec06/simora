# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Addresses of symbols in a 32-bit little-endian ELF file, without a toolchain."""
import struct
from pathlib import Path


def symbols(path: Path, names) -> dict:
    """{name: address} for those of the names that the firmware has (a stripped file has none)."""
    return {name: at for name, (at, _) in objects(path, names).items()}


def objects(path: Path, names) -> dict:
    """{name: (address, size)} for those of the names that the firmware has."""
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
            if section and text in want:
                out[want[text]] = (value, length_)
    return out
