# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora setup` and `simora doctor` (simora/install.py), without a network: archives of a few bytes in a folder."""
import hashlib
import io
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from simora import install

ROOT = Path(__file__).resolve().parents[1]
NAME = install.QEMU_PACK.format(machine=install.machine())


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
        install.qemu_pack(source, install.machine(), say=str)
        assert install.engine("QEMU_XTENSA") == str(install.cache() / "qemu-pack" / "bin" / "qemu-system-xtensa")
        assert "9.2.2" in install.answers(install.engine("QEMU_RISCV32"))
    monkeypatch.setenv("QEMU_XTENSA", "/my/own")
    assert install.engine("QEMU_XTENSA") == "/my/own"


def test_another_file_than_expected_is_refused_and_leaves_nothing(clean):
    where = pack(clean / "pack")
    with open(where / f"{NAME}.tar.gz", "ab") as f:
        f.write(b"x")
    with pytest.raises(install.SetupError, match="nothing was installed"):
        install.qemu_pack(str(where), install.machine(), say=str)
    with pytest.raises(install.SetupError, match="this Simora needs simora-qemu"):
        install.qemu_pack(str(clean), install.machine(), say=str)
    assert install.engine("QEMU_XTENSA") is None and not (install.cache() / "qemu-pack").exists()


def test_an_archive_cannot_write_elsewhere(clean):
    with pytest.raises((install.SetupError, tarfile.TarError)):
        install.qemu_pack(str(pack(clean / "pack", name="../../evil")), install.machine(), say=str)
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


def test_links_inside_an_archive_are_kept_and_links_out_refused(clean):
    def archive(target):
        f = clean / "a.tar.gz"
        with tarfile.open(f, "w:gz") as tar:
            m = tarfile.TarInfo("renode/plugins/x/lib/socket")
            m.type, m.linkname = tarfile.SYMTYPE, target
            tar.addfile(m)
        return f
    install.unpack(archive("../../../libs/socket"), clean / "out")   # Renode's own look like this
    assert (clean / "out" / "plugins" / "x" / "lib" / "socket").is_symlink()
    with pytest.raises(install.SetupError, match="unsafe"):
        install.unpack(archive("../../../../../etc"), clean / "out2")


def test_the_package_may_be_reached_by_a_link(clean):
    """Fedora's virtual environments: lib64 is a link to lib; shared C# text was then left out of the models."""
    import sys
    (clean / "by-link").symlink_to(ROOT)
    code = "from simora.engines import renode as r; print(r.model_file(r.STM32F4_DMA) != r.STM32F4_DMA, r.model_file(r.STM32F4_ADC) != r.STM32F4_ADC)"
    r = subprocess.run([sys.executable, "-c", code], env={"PYTHONPATH": str(clean / "by-link"), "XDG_CACHE_HOME": str(clean)}, cwd=clean, capture_output=True, text=True)
    assert r.stdout.split() == ["True", "True"], r.stderr


def test_platformio_beside_this_python_is_found(clean, monkeypatch):
    """`<environment>/bin/simora` called by its path: the environment's other programs are not on the path."""
    monkeypatch.setattr(install.Path, "home", lambda: clean)
    monkeypatch.setattr(install.sys, "executable", str(clean / "v" / "bin" / "python3"))
    monkeypatch.setenv("PATH", str(clean))
    assert install.platformio() is None
    (clean / "v" / "bin").mkdir(parents=True)
    (clean / "v" / "bin" / "pio").touch()
    assert install.platformio() == str(clean / "v" / "bin" / "pio")


def test_every_page_that_a_message_names_can_be_read():
    import re
    named = {m for f in (ROOT / "simora").rglob("*.py") for m in re.findall(r"docs/([a-z-]+)\.md", f.read_text())} - {"lessons"}   # lessons: in comments, for us
    named |= set(re.findall(r"\]\(([a-z-]+)\.md", (ROOT / "docs" / "start.md").read_text()))
    assert named <= set(install.PAGES)
    said = []
    assert install.docs("docs/limits.md", said.append) == 0 and said[0].startswith("# ")
    said.clear()
    assert install.docs("nothing", said.append) == 1 and len(said) == len(install.PAGES)


def test_a_silent_part_on_wires_by_hand_is_not_told_to_use_them():
    from types import SimpleNamespace as N

    from simora.runexpect import Expectations
    said = [Expectations.silent_parts(N(parts={"oven": N(cs="GPIO10", trace=[], on_wires=w)}))[0] for w in (True, False)]
    assert "software SPI" not in said[0] and "software SPI" in said[1]


def test_a_debugger_is_seen_in_a_macs_netstat():
    from simora.engines.gdbwait import mac_established
    said = ("Active Internet connections (including servers)\nProto Recv-Q Send-Q  Local Address          Foreign Address        (state)\n"
            "tcp4       0      0  127.0.0.1.3333         127.0.0.1.50312        ESTABLISHED\ntcp4       0      0  127.0.0.1.3334         *.*                    LISTEN\n")
    assert mac_established(said, 3333) and not mac_established(said, 3334) and not mac_established(said, 333)


def test_the_version_has_an_entry_among_the_changes(capsys):
    import re

    import pytest

    from simora import __version__
    from simora.__main__ import main
    top = re.search(r"^## (\S+) ", (Path(__file__).parents[1] / "CHANGELOG.md").read_text(), re.M).group(1)
    assert top == __version__
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and capsys.readouterr().out.strip() == f"simora {__version__}"


def test_a_build_that_simora_starts_sends_no_telemetry(monkeypatch):
    monkeypatch.delenv("PLATFORMIO_SETTING_ENABLE_TELEMETRY", raising=False)
    assert install.pio_env()["PLATFORMIO_SETTING_ENABLE_TELEMETRY"] == "no"
    from simora.build import run_logged
    code, log = run_logged([sys.executable, "-c", "import os; print(os.environ['PLATFORMIO_SETTING_ENABLE_TELEMETRY'])"], Path.cwd(), 20)
    assert (code, log.strip()) == (0, "no")
    monkeypatch.setenv("PLATFORMIO_SETTING_ENABLE_TELEMETRY", "yes")   # the user's word counts
    assert install.pio_env()["PLATFORMIO_SETTING_ENABLE_TELEMETRY"] == "yes"


def test_every_platformio_platform_has_one_version():
    root, seen = ROOT, {}
    for f in [*root.glob("spikes/*/platformio.ini"), root / "simora/buildbase/platformio.ini"]:
        for name, version in re.findall(r"^platform\s*=\s*([\w-]+)(?:@([\d.]+))?(?!\S)", f.read_text(), re.M):
            seen.setdefault(name, {}).setdefault(version, f.parent.name)
    assert set(seen) >= {"espressif32", "ststm32", "nordicnrf52", "nxpimxrt"}
    assert {n: v for n, v in seen.items() if len(v) != 1 or "" in v} == {}
