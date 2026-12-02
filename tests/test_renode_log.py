"""The Renode log cap: past SIMORA_ENGINE_LOG_MB only errors are logged (a firmware fault loop filled the disk)."""
from simora.engines import renode


def test_log_over_the_cap_switches_renode_to_errors_once(tmp_path, monkeypatch):
    monkeypatch.setattr(renode, "LOG_CAP", 1000)
    e = renode.Renode.__new__(renode.Renode)
    sent = []
    e.cmd = lambda line, timeout=60: sent.append(line) or ""
    e._log_path, e._log_muted = tmp_path / "renode.log", False
    e._log_path.write_text("x" * 999)
    e._cap_log()
    assert sent == []
    e._log_path.write_text("x" * 1001)
    e._cap_log()
    e._cap_log()
    assert sent == ["logLevel 3"] and "only errors" in e._log_path.read_text()
