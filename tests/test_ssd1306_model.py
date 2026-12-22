# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SSD1306 model: control bytes, addressing modes, orientation, inverse/all-on/off, hash and PNG."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402

INIT = bytes([0x00, 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x00, 0xA1, 0xC8,
              0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF])


def oled():
    m = model.load("ssd1306")
    m.i2c_write(INIT)
    m.i2c_write(bytes([0x00, 0x21, 0, 127, 0x22, 0, 7]))
    return m


def test_init_powers_on_and_blank():
    m = oled()
    assert m.on and m.mode == 0 and m.remap and m.flip and m.lit() == 0


def test_horizontal_mode_wraps_to_next_page_and_orientation():
    m = oled()
    m.i2c_write(bytes([0x40]) + bytes([0x01] * 128))      # row 0 of the memory, whole page 0
    rows = m.pixels()
    assert sum(rows[0]) == 128 and m.lit() == 128         # A1h + C8h: memory row 0 is the top row
    assert (m.page, m.col) == (1, 0)


def test_co_bit_pairs_and_command_arguments_split_across_writes():
    m = oled()
    m.i2c_write(bytes([0x80, 0xB3, 0x80, 0x02, 0x80, 0x10]))   # Co=1 pairs: page 3, column 2
    assert (m.page, m.col) == (3, 2)
    m.i2c_write(bytes([0x00, 0xA8]))
    m.i2c_write(bytes([0x00, 0x1F]))                           # argument in the next write: 32 rows
    assert m.mux == 32 and len(m.pixels()) == 32


def test_page_and_vertical_modes():
    m = oled()
    m.i2c_write(bytes([0x00, 0x20, 0x02, 0xB2, 0x00, 0x10]))   # page mode, page 2, column 0
    m.i2c_write(bytes([0x40, 0xAA, 0xBB]))
    assert m.gddram[2][0] == 0xAA and m.gddram[2][1] == 0xBB
    m.i2c_write(bytes([0x00, 0x20, 0x01, 0x21, 5, 6, 0x22, 0, 1]))   # vertical, columns 5..6, pages 0..1
    m.i2c_write(bytes([0x40, 1, 2, 3, 4, 5]))
    assert (m.gddram[0][5], m.gddram[1][5], m.gddram[0][6], m.gddram[1][6]) == (5, 2, 3, 4)   # 5th byte wrapped


def test_display_states_inverse_all_on_and_off():
    m = oled()
    m.i2c_write(bytes([0x40, 0xFF]))
    one = m.lit()
    m.i2c_write(bytes([0x00, 0xA7]))
    assert m.lit() == 128 * 64 - one                           # inverse
    m.i2c_write(bytes([0x00, 0xA6, 0xA5]))
    assert m.lit() == 128 * 64                                 # all on, memory ignored
    m.i2c_write(bytes([0x00, 0xAE]))
    assert not m.on and m.lit() == 0                           # off shows nothing, memory kept
    assert m.gddram[0][0] == 0xFF and m.i2c_read(1) == b"\x40"


def test_region_hash_and_png(tmp_path):
    m = oled()
    m.i2c_write(bytes([0x40, 0xFF, 0xFF]))
    assert m.lit([0, 0, 2, 8]) == 16 and m.lit([0, 8, 128, 56]) == 0   # A1h + C8h: page 0, columns 0-1 at the top left
    h = m.bitmap_sha256()
    m.i2c_write(bytes([0x00, 0x21, 0, 127, 0x22, 0, 7, 0x40, 0xFF, 0xFF]))
    assert m.bitmap_sha256() == h
    m.i2c_write(bytes([0x40, 0x01]))
    assert m.bitmap_sha256() != h
    m.png(tmp_path / "o.png", scale=2)
    data = (tmp_path / "o.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(data[16:20], "big") == 256
