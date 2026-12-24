# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The i.MX RT1064 image that runs from flash: where it starts, and no .bss zeros over the code copied to the ITCM."""
import struct

from simora.engines.renode import flash_image


def elf(*segments):
    heads = b"".join(struct.pack("<8I", 1, 0, virt, load, stored, size, 5, 4) for virt, load, stored, size in segments)
    return b"\x7fELF\x01" + bytes(23) + struct.pack("<I", 52) + bytes(10) + struct.pack("<HH", 32, len(segments)) + bytes(6) + heads


def test_an_image_in_flash(tmp_path):
    f = tmp_path / "fw.elf"
    f.write_bytes(elf((0x70002000, 0x70002000, 64, 64), (0, 0x70002100, 16, 16), (0x20000000, 0x70002100, 0, 4096)))
    copy, vectors = flash_image(f, tmp_path)
    assert vectors == 0x70002000 and copy != f
    sizes = [struct.unpack_from("<I", copy.read_bytes(), 52 + 32 * k + 20)[0] for k in range(3)]
    assert sizes == [64, 16, 0]


def test_an_image_in_ram_stays_as_it_is(tmp_path):
    f = tmp_path / "fw.elf"
    f.write_bytes(elf((0, 0, 64, 64), (0x20000000, 64, 8, 4096)))
    assert flash_image(f, tmp_path) == (f, None)
