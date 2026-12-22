# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The local MCP server (simora/mcp.py) over real stdio: handshake, tool list, calls, errors."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _talk(msgs, tmp_path):
    p = subprocess.run([sys.executable, "-m", "simora", "mcp", "--work", str(tmp_path)], cwd=ROOT,
                       input="".join(json.dumps(m) + "\n" for m in msgs), capture_output=True, text=True, timeout=60,
                       env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    return [json.loads(l) for l in p.stdout.splitlines()]   # every stdout line must be a protocol message


def test_handshake_tools_and_calls(tmp_path):
    fw = tmp_path / ".pio/build/esp32c3/firmware.elf"   # the check wants a firmware file; nothing builds one here
    fw.parent.mkdir(parents=True)
    fw.write_bytes(b"")
    scenario = tmp_path / "sim" / "scenario.yaml"
    scenario.parent.mkdir()
    scenario.write_text((ROOT / "spikes/i2c-env/sim/scenario-esp32c3.yaml").read_text())
    out = _talk([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "simora_models", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "simora_check", "arguments": {"scenario": str(scenario)}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "resources/list"},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "board_info", "arguments": {"board": "esp32c3"}}},
    ], tmp_path)
    by = {m["id"]: m for m in out}
    assert len(out) == 7   # the notification gets no answer
    assert by[1]["result"]["serverInfo"]["name"] == "simora" and by[1]["result"]["protocolVersion"] == "2025-06-18"
    names = {t["name"] for t in by[2]["result"]["tools"]}
    assert {"build_and_run", "wire", "board_info", "simora_run", "simora_check", "simora_models"} <= names
    bar = next(t for t in by[2]["result"]["tools"] if t["name"] == "build_and_run")
    assert "actions" in bar["inputSchema"]["properties"] and "app_cpp" not in bar["inputSchema"].get("required", [])
    models = json.loads(by[3]["result"]["content"][0]["text"])
    assert any(m["name"] == "sht3x" and m["proof"] == "twin" for m in models)
    assert json.loads(by[4]["result"]["content"][0]["text"])["ok"] is True
    assert by[5]["result"]["isError"] and "no tool" in by[5]["result"]["content"][0]["text"]
    assert by[6]["error"]["code"] == -32601
    assert not by[7]["result"]["isError"] and "GPIO" in by[7]["result"]["content"][0]["text"]
