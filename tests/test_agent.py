"""The assistant's loop (S3-05) with a scripted model and fake tools: tool calls, results, replies."""
import asyncio

from simora.agent import TOOLS, Agent, ScriptedModel


class FakeBench:
    def __init__(self):
        self.calls = []

    async def tool_board_info(self, board):
        self.calls.append(("board_info", board))
        return {"i2c_bus": "i2c0"}

    async def tool_build_and_run(self, board, app_cpp, parts):
        self.calls.append(("build_and_run", board, len(parts)))
        return {"ok": True, "serial_first_3s": ["[I] T 23.4 C"]}


def test_agent_runs_tools_and_answers():
    model = ScriptedModel([
        [{"type": "text", "text": "Building it."},
         {"type": "tool_use", "id": "u1", "name": "board_info", "input": {"board": "esp32c3"}}],
        [{"type": "tool_use", "id": "u2", "name": "build_and_run",
          "input": {"board": "esp32c3", "app_cpp": "VR_APP() {}", "parts": [{"name": "env", "model": "bme280", "address": 118}]}}],
        [{"type": "tool_use", "id": "u3", "name": "no_such_tool", "input": {}}],
        [{"type": "text", "text": "It prints 23.4 C."}]])
    said, bench = [], FakeBench()
    asyncio.run(Agent(bench, model, said.append).ask("a thermometer"))
    assert bench.calls == [("board_info", "esp32c3"), ("build_and_run", "esp32c3", 1)]
    texts = [m["text"] for m in said if m["role"] == "assistant"]
    assert texts == ["Building it.", "It prints 23.4 C."]
    results = model.seen[2][-1]["content"]
    assert results[0]["tool_use_id"] == "u2" and "23.4" in results[0]["content"]
    assert "error" in model.seen[3][-1]["content"][0]["content"]   # an unknown tool answers an error


def test_agent_without_a_model_says_how_to_enable_it():
    said = []
    asyncio.run(Agent(FakeBench(), None, said.append).ask("hi"))
    assert "ANTHROPIC_API_KEY" in said[0]["text"]


def test_tool_schemas_name_bench_methods():
    from simora.app import Bench
    assert all(hasattr(Bench, "tool_" + t["name"]) for t in TOOLS)
