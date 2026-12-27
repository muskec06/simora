# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A firmware with Wi-Fi or Bluetooth on an engine without a radio is told so before the run."""
import struct

from simora.elfsym import radio_note


def elf(path, names):
    """The smallest ELF file with a symbol table: null, symbols, strings."""
    strings, symbols = b"\0", bytes(16)
    for name in names:
        symbols += struct.pack("<IIIBBH", len(strings), 0x42000000, 4, 0x12, 0, 1)
        strings += name.encode() + b"\0"
    at = 52
    heads = [bytes(40), struct.pack("<10I", 0, 2, 0, 0, at, len(symbols), 2, 1, 4, 16), struct.pack("<10I", 0, 3, 0, 0, at + len(symbols), len(strings), 0, 0, 1, 0)]
    head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HHIIIIIHHHHHH", 2, 243, 1, 0, 0, at + len(symbols) + len(strings), 0, 52, 0, 0, 40, 3, 2)
    path.write_bytes(head + symbols + strings + b"".join(heads))
    return path


def test_radio_note(tmp_path):
    wifi = elf(tmp_path / "a.elf", ["app_main", "esp_wifi_start"])
    both = elf(tmp_path / "b.elf", ["esp_wifi_start", "esp_bt_controller_enable"])
    assert "has Wi-Fi and QEMU has no radio" in radio_note(wifi, "qemu") and "esp-emu" in radio_note(wifi, "qemu")
    assert "has Wi-Fi and Bluetooth and" in radio_note(both, "qemu")


def test_no_note(tmp_path):
    assert radio_note(elf(tmp_path / "a.elf", ["esp_wifi_start"]), "esp-emu") == ""
    assert radio_note(elf(tmp_path / "b.elf", ["app_main"]), "qemu") == ""
    assert radio_note(tmp_path / "none.elf", "qemu") == ""
