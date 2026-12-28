# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora setup` and `simora doctor` (simora/install.py), without a network: archives of a few bytes in a folder."""
import hashlib
import io
import platform
import subprocess
import tarfile
from pathlib import Path

import pytest

from simora import install

ROOT = Path(__file__).resolve().parents[1]
NAME = install.QEMU_PACK.format(machine=platform.machine())


@pytest.fixture
def clean(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    for v in install.ENGINES:
        monkeypatch.delenv(v, raising=False)
    return tmp_path


def pack(folder: Path, says: str = "QEMU emulator version 9.2.2", name: str = "") -> Path:
    folder.mkdir()
    f = folder / f"{NAME}.tar.gz"
    with tarfile.open(f, "w:gz") as tar:
        for exe in ("xtensa", "riscv32"):
            data = f"#!/bin/sh\necho '{says}'\n".encode()
            m = tarfile.TarInfo(name or f"{NAME}/bin/qemu-system-{exe}")
            m.size, m.mode = len(data), 0o755
            tar.addfile(m, io.BytesIO(data))
    (folder / f"{NAME}.sha256").write_text(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n")
    return folder


def test_the_name_is_the_one_that_the_pack_has():
    out = subprocess.run(["bash", str(ROOT / "scripts" / "qemu-pack.sh"), "name"], capture_output=True, text=True, check=True).stdout.strip()
    assert out == NAME, "the patches changed: write the new hash into QEMU_PACK (simora/install.py)"


def test_a_pack_from_a_folder_or_its_archive_is_found_without_variables(clean, monkeypatch):
    where = pack(clean / "pack")
    for source in (str(where), str(where / f"{NAME}.tar.gz")):
        install.qemu_pack(source, platform.machine(), say=str)
        assert install.engine("QEMU_XTENSA") == str(install.cache() / "qemu-pack" / "bin" / "qemu-system-xtensa")
        assert "9.2.2" in install.answers(install.engine("QEMU_RISCV32"))
    monkeypatch.setenv("QEMU_XTENSA", "/my/own")
    assert install.engine("QEMU_XTENSA") == "/my/own"


def test_another_file_than_expected_is_refused_and_leaves_nothing(clean):
    where = pack(clean / "pack")
    with open(where / f"{NAME}.tar.gz", "ab") as f:
        f.write(b"x")
    with pytest.raises(install.SetupError, match="nothing was installed"):
        install.qemu_pack(str(where), platform.machine(), say=str)
    with pytest.raises(install.SetupError, match="this Simora needs simora-qemu"):
        install.qemu_pack(str(clean), platform.machine(), say=str)
    assert install.engine("QEMU_XTENSA") is None and not (install.cache() / "qemu-pack").exists()


def test_an_archive_cannot_write_elsewhere(clean):
    with pytest.raises((install.SetupError, tarfile.TarError)):
        install.qemu_pack(str(pack(clean / "pack", name="../../evil")), platform.machine(), say=str)
    assert not list(clean.rglob("evil"))


def test_doctor_names_the_command_and_a_run_says_the_same(clean, monkeypatch):
    from simora.engines import qemu, renode
    said = []
    assert install.doctor(said.append) == 1
    assert any(s.startswith("missing  RENODE") and s.endswith("simora setup") for s in said)
    for exe, option in ((renode.default_exe, "simora setup "), (qemu.default_exe, "simora setup --qemu")):
        with pytest.raises(renode.EngineError, match=option):
            exe()
    broken = clean / "broken"
    broken.write_text("#!/bin/sh\necho 'libfoo.so: not found' >&2\nexit 127\n")
    broken.chmod(0o755)
    monkeypatch.setenv("RENODE", str(broken))
    said.clear()
    assert install.doctor(said.append) == 1 and any(s.startswith("broken   RENODE") and "libfoo.so" in s for s in said)


def test_setup_leaves_what_is_there(clean, monkeypatch):
    monkeypatch.setenv("RENODE", "/bin/true")
    monkeypatch.setattr(install, "fetch", lambda *a, **k: pytest.fail("nothing to fetch"))
    monkeypatch.setattr(install, "doctor", lambda say: 0)
    assert install.setup(say=str) == 0
