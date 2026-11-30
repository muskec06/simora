"""tools/report.py: entries append to the month file with the commits since the previous entry."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("report", Path(__file__).resolve().parents[1] / "tools" / "report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def test_add_and_last(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(report, "DIR", tmp_path)
    monkeypatch.setattr(report, "STATE", tmp_path / ".last.json")
    monkeypatch.setattr(report, "repos", lambda: {})
    assert report.main(["add", "First", "--plan", "S9-01", "--note", "did a", "--checks", "pytest 1"]) == 0
    assert report.main(["add", "Second", "--note", "did b"]) == 0
    files = list(tmp_path.glob("*.md"))
    assert len(files) == 1 and files[0].read_text().count("\n## ") == 2
    capsys.readouterr()
    report.main(["last"])
    out = capsys.readouterr().out
    assert out.startswith("## ") and "Second" in out and "First" not in out
    assert (tmp_path / ".last.json").exists()
