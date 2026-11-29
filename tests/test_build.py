"""Build slots (S3-03): syncing a project into a slot keeps unchanged files untouched."""
import os

from simora.build import project_files, sync


def test_sync_writes_only_changes_and_removes_stale(tmp_path):
    proj, slot = tmp_path / "p", tmp_path / "s"
    (proj / "src").mkdir(parents=True)
    (proj / "src" / "app.cpp").write_text("int a;")
    (proj / "platformio.ini").write_text("[env:x]")
    (proj / ".pio").mkdir()
    (proj / ".pio" / "junk").write_text("build output")
    assert sync(proj, slot) == {"written": 2, "removed": 0}
    os.utime(slot / "platformio.ini", (1, 1))
    (slot / ".simora-lock").write_text("")
    (slot / "src" / "old.cpp").write_text("stale")
    (proj / "src" / "app.cpp").write_text("int b;")
    assert sync(proj, slot) == {"written": 1, "removed": 1}
    assert (slot / "platformio.ini").stat().st_mtime == 1   # unchanged content: time kept
    assert (slot / "src" / "app.cpp").read_text() == "int b;"
    assert not (slot / "src" / "old.cpp").exists() and (slot / ".simora-lock").exists()
    assert ".pio/junk" not in project_files(proj)
