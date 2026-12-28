# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The flash image from the parts of a build, byte for byte what `esptool merge_bin --fill-flash-size` wrote before."""
import struct

import pytest

from simora.engines import qemu


def build(folder, app_at=0x10000, app=b"app"):
    folder.mkdir()
    (folder / "bootloader.bin").write_bytes(bytes([0xE9, 1, 2, 0x20]) + b"boot")   # the header says 4 MB
    (folder / "partitions.bin").write_bytes(struct.pack("<HBBII", 0x50AA, 0, 0, app_at, 0x100000) + bytes(20) + b"\xff" * 64)
    (folder / "firmware.bin").write_bytes(app)
    return folder


def test_every_part_is_where_the_table_says(tmp_path):
    data = qemu.flash_image(build(tmp_path / "b", 0x20000), tmp_path, "esp32").read_bytes()
    assert len(data) == 4 << 20 and data[0x1004:0x1008] == b"boot" and data[0x8000:0x8002] == b"\xaa\x50" and data[0x20000:0x20003] == b"app"
    assert data.count(b"\xff") == (4 << 20) - 8 - 32 - 3   # erased flash between them


def test_parts_that_do_not_fit_are_refused(tmp_path):
    with pytest.raises(qemu.EngineError, match="overlaps"):
        qemu.flash_image(build(tmp_path / "b", 0x8010), tmp_path, "esp32")
    with pytest.raises(qemu.EngineError, match="4 MB"):
        qemu.flash_image(build(tmp_path / "c", 0x3FFFFE), tmp_path, "esp32")
