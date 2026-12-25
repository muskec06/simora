# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The flash of an ESP board is as large as the firmware's image header asks for (phase 25/01)."""
import pytest

from simora.engines.qemu import flash_size
from simora.engines.renode import EngineError


@pytest.mark.parametrize("chip, code, size", [("esp32s3", 4, "16MB"), ("esp32s3", 2, "8MB"), ("esp32", 2, "4MB"), ("esp32", 3, "8MB"), ("esp32c6", 4, "16MB")])
def test_size_from_the_header(tmp_path, chip, code, size):
    (tmp_path / "bootloader.bin").write_bytes(bytes([0xE9, 3, 2, code << 4 | 0xF]))
    assert flash_size(tmp_path, chip) == size


def test_no_header_no_guess(tmp_path):
    (tmp_path / "bootloader.bin").write_bytes(b"test")
    assert flash_size(tmp_path, "esp32") == "4MB"


def test_more_than_qemu_has(tmp_path):
    (tmp_path / "bootloader.bin").write_bytes(bytes([0xE9, 3, 2, 0x5F]))
    with pytest.raises(EngineError, match="16 MB"):
        flash_size(tmp_path, "esp32s3")
