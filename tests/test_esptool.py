# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Finding esptool in PlatformIO's packages: the old Python package, the new program, or neither."""
import pytest

from simora.engines import qemu


@pytest.fixture
def packages(tmp_path, monkeypatch):
    monkeypatch.delenv("SIMORA_ESPTOOL", raising=False)
    monkeypatch.setattr(qemu.Path, "home", lambda: tmp_path)
    return tmp_path / ".platformio" / "packages"


@pytest.mark.parametrize("name, start", [("tool-esptoolpy/esptool.py", ["python3"]), ("tool-esptool/esptool", [])])
def test_found(packages, name, start):
    f = packages / name
    f.parent.mkdir(parents=True)
    f.touch()
    assert qemu.esptool() == start + [str(f)]


def test_missing_says_what_to_do(packages):
    with pytest.raises(qemu.EngineError, match="SIMORA_ESPTOOL"):
        qemu.esptool()
