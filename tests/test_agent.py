# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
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


def test_models_are_offered_only_with_their_key():
    from simora.agent import available_models, make_model
    assert available_models({}) == []
    ids = [m["id"] for m in available_models({"MOONSHOT_API_KEY": "x"})]
    assert ids == ["kimi-k3"]
    assert make_model("kimi-k3", {}) is None                       # twin: no key, no model
    assert make_model("kimi-k3", {"MOONSHOT_API_KEY": "x"}).model == "kimi-k3"
    assert make_model("no-such", {"MOONSHOT_API_KEY": "x"}) is None


def test_openai_format_round_trip_keeps_tools_and_reasoning():
    from simora.agent import OpenAIModel
    msgs = [{"role": "user", "content": "a thermometer"},
            {"role": "assistant", "content": [{"type": "reasoning", "text": "think"}, {"type": "text", "text": "Building."},
                                              {"type": "tool_use", "id": "c1", "name": "board_info", "input": {"board": "esp32c3"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "{}"}]}]
    o = OpenAIModel.to_openai(msgs)
    assert [m["role"] for m in o] == ["system", "user", "assistant", "tool"]
    assert o[2]["reasoning_content"] == "think" and o[2]["content"] == "Building."
    assert o[2]["tool_calls"][0]["function"] == {"name": "board_info", "arguments": '{"board": "esp32c3"}'}
    assert o[3] == {"role": "tool", "tool_call_id": "c1", "content": "{}"}
    back = OpenAIModel.from_openai({"choices": [{"message": {"content": None, "reasoning_content": "r",
                                    "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "wire", "arguments": '{"board": "esp32"}'}}]}}],
                                    "usage": {"prompt_tokens": 10, "completion_tokens": 3}})
    assert back["stop_reason"] == "tool_use" and back["usage"] == {"input": 10, "output": 3}
    assert back["content"] == [{"type": "reasoning", "text": "r"},
                               {"type": "tool_use", "id": "c2", "name": "wire", "input": {"board": "esp32"}}]


def test_openai_model_posts_with_bearer_key_and_tools():
    import http.server, json as js, threading
    from simora.agent import OpenAIModel, TOOLS
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen["auth"] = self.headers["Authorization"]
            seen["body"] = js.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = js.dumps({"choices": [{"message": {"content": "hi"}}], "usage": {}}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    r = OpenAIModel("k", "kimi-k3", f"http://127.0.0.1:{srv.server_port}/v1/chat/completions")([{"role": "user", "content": "x"}])
    srv.server_close()
    assert seen["auth"] == "Bearer k" and seen["body"]["model"] == "kimi-k3"
    assert len(seen["body"]["tools"]) == len(TOOLS) and r["content"] == [{"type": "text", "text": "hi"}]


def test_openrouter_reasoning_details_and_cost_are_kept():
    from simora.agent import OpenAIModel, make_model
    r = OpenAIModel.from_openai({"choices": [{"message": {"reasoning": "plan", "reasoning_details": [{"type": "reasoning.text", "text": "plan"}],
                                                          "tool_calls": [{"id": "c", "type": "function", "function": {"name": "wire", "arguments": "{}"}}]}}],
                                 "usage": {"prompt_tokens": 5, "completion_tokens": 2, "cost": 0.0012}})
    assert r["usage"] == {"input": 5, "output": 2, "cost": 0.0012}
    back = OpenAIModel.to_openai([{"role": "assistant", "content": r["content"]}])[1]
    assert back["reasoning_details"] == [{"type": "reasoning.text", "text": "plan"}] and back["reasoning_content"] == "plan"
    m = make_model("or:deepseek-v4-flash", {"OPENROUTER_API_KEY": "k"})
    assert m.extra == {"usage": {"include": True}} and m.model == "deepseek/deepseek-v4-flash"
    assert make_model("kimi-k3", {"MOONSHOT_API_KEY": "k"}).extra == {}   # twin: only OpenRouter reports cost


def test_a_reply_cut_off_at_the_output_limit_is_continued_not_ended():
    import asyncio
    from simora import agent
    r = agent.OpenAIModel.from_openai({"choices": [{"finish_reason": "length", "message": {"reasoning": "long thought"}}]})
    assert r["stop_reason"] == "max_tokens"
    script = [{"content": [{"type": "reasoning", "text": "..."}], "stop_reason": "max_tokens"},
              {"content": [{"type": "text", "text": "done"}], "stop_reason": "end_turn"}]
    calls = []

    def model(messages):
        calls.append(messages[-1]["content"])
        return script.pop(0)
    a = agent.Agent(object(), model, lambda m: None)
    asyncio.run(a.ask("make a thermostat"))
    assert a.stats["calls"] == 2 and "cut off" in calls[1]


def test_the_default_model_is_the_evaluations_pick(monkeypatch):
    from simora import agent
    for k in ("SIMORA_MODEL", "SIMORA_SCRIPTED_MODEL", "MOONSHOT_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    assert agent.default_model().id == "or:claude-haiku-5.5"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert agent.default_model().id == "claude-haiku-5-5"
    assert [m["id"] for m in agent.available_models() if m.get("recommended")] == ["claude-haiku-5-5", "or:claude-haiku-5.5"]


def test_driver_api_knows_verinos_own_headers(tmp_path, monkeypatch):
    from simora.agent import driver_header
    (tmp_path / "v/src").mkdir(parents=True)
    (tmp_path / "d/drivers/bme280/src").mkdir(parents=True)
    (tmp_path / "v/src/verino_settings.h").write_text("class Settings {};")
    (tmp_path / "v/src/verino.h").write_text("class Pin {};")
    (tmp_path / "d/drivers/bme280/src/bme280.h").write_text("class Bme280 {};")
    monkeypatch.setenv("VERINO_DIR", str(tmp_path / "v"))
    monkeypatch.setenv("VERINO_DRIVERS_DIR", str(tmp_path / "d"))
    assert "class Settings" in driver_header("settings") and "class Settings" in driver_header("verino_settings")
    assert "class Pin" in driver_header("verino") and "class Bme280" in driver_header("bme280")
    assert "drivers: bme280; Verino's own headers: verino, settings" in driver_header("nvs")


def test_outputs_tell_state_and_rate():
    from types import SimpleNamespace
    from simora.bench import Bench
    run = SimpleNamespace(vt=5.0, pin_level={"G1": 1, "G3": 0}, pwm_events=[("G2", 25.0, 1000.0, 1.0)],
                          pin_events=[("G1", i % 2, 3.0 + i * 0.1, 1 - i % 2) for i in range(20)] + [("G3", 0, 4.9, None)])
    sess = SimpleNamespace(run=run, gpio={"a": {"type": "led", "pin": "G1"}, "b": {"type": "led", "pin": "G2"}, "c": {"type": "relay", "pin": "G3"},
                                          "d": {"type": "led", "pin": "G4"}, "k": {"type": "button", "pin": "G1"}})
    b = Bench.__new__(Bench)
    b.sess = sess
    out = b.output_states()
    assert out["a"] == {"on": True, "blinks_hz": 5.0} and out["b"]["brightness_pct"] == 25.0
    assert out["c"] == {"on": False} and "d" not in out and "k" not in out   # a pin nobody drives has no state
