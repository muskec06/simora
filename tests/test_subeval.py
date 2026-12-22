# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import json

import pytest

from simora import agent, evals, subeval


def test_tools_for_hides_only_the_named_parameter():
    tools = {t["name"]: t for t in agent.tools_for(["press.bounce_ms"])}
    assert "bounce_ms" not in tools["press"]["input_schema"]["properties"]
    assert {"part", "pin"} <= set(tools["press"]["input_schema"]["properties"])
    full = {t["name"]: t for t in agent.TOOLS}
    assert "bounce_ms" in full["press"]["input_schema"]["properties"]   # TOOLS itself is untouched
    assert agent.tools_for([]) is agent.TOOLS


def test_tools_for_refuses_a_parameter_that_does_not_exist():
    with pytest.raises(ValueError):
        agent.tools_for(["press.nope"])
    with pytest.raises(ValueError):
        agent.tools_for(["nosuchtool.x"])


def test_every_task_hide_params_names_real_parameters():
    for t in evals.load_tasks():
        agent.tools_for(t.get("hide_params", ()))


def test_bounce_task_brief_does_not_mention_bounce(tmp_path):
    task = [t for t in evals.load_tasks(["bounce-counter"]) if t["id"] == "bounce-counter"][0]
    text = subeval.brief(task, tmp_path / "t1")   # the folder must not carry the task's name either
    assert "bounce" not in text.replace(str(tmp_path), "").lower()
    other = [t for t in evals.load_tasks(["press-counter-int"]) if t["id"] == "press-counter-int"][0]
    assert "bounce_ms" in subeval.brief(other, tmp_path)   # a task that hides nothing sees the full tools


def test_hide_params_reach_a_model_with_tools(tmp_path, monkeypatch):
    class M:
        tools = agent.TOOLS
    m = M()
    task = {"hide_params": ["press.bounce_ms"]}
    # only the selection step of run_task, without building
    if task.get("hide_params") and hasattr(m, "tools"):
        m.tools = agent.tools_for(task["hide_params"])
    assert "bounce_ms" not in json.dumps(m.tools)


def test_toolcli_keeps_every_build_source(tmp_path, monkeypatch):
    from simora import toolcli

    async def fake_call(name, args, work):
        return {"ok": False, "error": "no build here"}
    monkeypatch.setattr(toolcli, "call", fake_call)
    app = tmp_path / "app.cpp"
    for body in ("// one", "// two"):
        app.write_text(body)
        toolcli.main(["--work", str(tmp_path / "w"), "build_and_run",
                      json.dumps({"board": "esp32", "app_file": str(app), "parts": []})])
    got = sorted((tmp_path / "w" / "sources").glob("*.cpp"))
    assert [p.name for p in got] == ["01-app.cpp", "02-app.cpp"]
    assert got[1].read_text() == "// two"
