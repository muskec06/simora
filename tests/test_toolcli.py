"""The workbench tools as a command (simora/toolcli.py): tools that need the running device say how to get it."""
import json

from simora import toolcli


def test_device_tool_points_to_actions(tmp_path, capsys):
    toolcli.main(["--work", str(tmp_path), "press", '{"part": "btn"}'])
    out = json.loads(capsys.readouterr().out)
    assert "action" in out["error"] and '"press": {"part": "btn"}' in out["error"]
    rec = json.loads((tmp_path / "calls.jsonl").read_text().splitlines()[-1])
    assert rec == {"tool": "press", "seconds": rec["seconds"], "ok": False}


def test_standalone_tool_still_answers(tmp_path, capsys):   # twin: a tool with no device runs as before
    toolcli.main(["--work", str(tmp_path), "board_info", '{"board": "esp32c3"}'])
    assert "error" not in json.loads(capsys.readouterr().out)


def test_set_on_a_simple_part_says_part_input():
    import pytest
    from simora.app import resolve_parts
    with pytest.raises(ValueError, match="part_input"):
        resolve_parts("esp32c3", [{"name": "mux", "type": "amux16", "set": {"c0": 0.5}}])
    resolve_parts("esp32c3", [{"name": "env", "model": "sht3x", "address": 0x44, "set": {"temperature_c": 20}}])  # twin
