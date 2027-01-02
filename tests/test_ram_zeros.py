# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Segments that are only a place in RAM are not loaded: Renode would write zeros over .noinit (simora/engines/renode.py)."""
import struct

from simora.engines.renode import vectors_in_flash, without_ram_zeros


def elf(path, *segments):
    """segments: (load address, bytes in the file, bytes in memory)"""
    head = bytearray(b"\x7fELF\x01\x01" + bytes(46))
    struct.pack_into("<I", head, 28, 52)
    struct.pack_into("<HH", head, 42, 32, len(segments))
    path.write_bytes(bytes(head) + b"".join(struct.pack("<8I", 1, 0, load, load, stored, length, 6, 4) for load, stored, length in segments))
    return path


def kinds(path):
    data = path.read_bytes()
    return [struct.unpack_from("<I", data, 52 + 32 * n)[0] for n in range(struct.unpack_from("<H", data, 44)[0])]


def test_only_empty_segments_in_ram_are_left_out(tmp_path):
    f = elf(tmp_path / "a.elf", (0x08000000, 64, 64), (0x08000040, 8, 400), (0x200004F8, 0, 0x600), (0x10000000, 0, 16))
    before = f.read_bytes()
    copy = without_ram_zeros(f, tmp_path)
    assert copy != f and kinds(copy) == [1, 1, 0, 0] and f.read_bytes() == before


def test_other_firmware_is_loaded_as_it_is(tmp_path):
    f = elf(tmp_path / "a.elf", (0x08000000, 64, 64), (0x20000000, 64, 96), (0x08000040, 0, 0x600))
    assert without_ram_zeros(f, tmp_path) == f
    (tmp_path / "b.bin").write_bytes(b"raw")
    assert without_ram_zeros(tmp_path / "b.bin", tmp_path) == tmp_path / "b.bin"


def test_the_files_own_header_is_not_written_to_the_flash(tmp_path):
    """A segment from the file's first byte whose first section comes later, as the linker makes it for the SAMD21's 0x2000."""
    f = elf(tmp_path / "a.elf", (0, 0x5484, 0x5484))
    table = struct.pack("<10I", *10 * [0]) + struct.pack("<10I", 0, 1, 6, 0x2000, 0x2000, 0x3484, 0, 0, 4, 0)   # the empty section and .text
    data = bytearray(f.read_bytes())
    struct.pack_into("<I", data, 32, len(data))
    struct.pack_into("<HH", data, 46, 40, 2)
    f.write_bytes(data + table)
    copy = without_ram_zeros(f, tmp_path)
    assert struct.unpack_from("<8I", copy.read_bytes(), 52) == (1, 0x2000, 0x2000, 0x2000, 0x3484, 0x3484, 6, 4)
    assert vectors_in_flash(copy, [("flash", "0x0", "0x40000")]) == 0x2000
