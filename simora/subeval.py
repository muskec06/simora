# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""simora subeval brief|grade <task> <dir>: a model under test run as a coding subagent (no API key).

brief writes <dir>/brief.md: the workbench assistant's system prompt, its tools (without a task's
hide_params) and the task's prompt, with how to call the tools as `simora tool` commands. The subagent works
only in <dir> and ends with <dir>/final.json ({"app_file", "parts"}). grade builds that final app fresh and
runs the task's own checks on it, then writes <dir>/grade.json with the counts from <dir>/work/calls.jsonl.
Every build's source is kept in <dir>/work/sources/ (simora/toolcli.py)."""
import argparse
import asyncio
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def brief(task: dict, d: Path) -> str:
    from .agent import SYSTEM, tools_for
    tools = "\n".join(f"- {t['name']}: {t['description']}\n  input schema: {json.dumps(t['input_schema'])}"
                      for t in tools_for(task.get("hide_params", ())))
    return f"""You are the workbench assistant of Simora, a simulator for small embedded devices. Do the user's request
below with ONLY these tools, called as a shell command (run each from {ROOT}, after
`. {ROOT}/scripts/env.sh`):

  python -m simora tool --work {d}/work <tool name> @<args.json>

The answer is JSON on stdout. Write the args file into {d}/ (for build_and_run you may give "app_file":
"<path of your app.cpp>" instead of "app_cpp"). build_and_run also takes "actions" that run on the device
before it stops, see `python -m simora tool --help`: every tool that needs the running device (press, set_input,
part_input, follow_signal, power_cycle, offer_update, ...) goes there, as {{"<tool>": {{<its arguments>}}}}; alone it has no device. A first build can take about 150 s: give the shell
command a timeout of 600000 ms. Do not read or change any file of the repositories, do not use the
network, do not look at other tasks or at simora/evals; work only in {d}.

When you are done, write {d}/final.json: {{"app_file": "<path of your final app.cpp>", "parts": [<the parts
list of your last good build>]}} and reply with one line: done, or what is missing.

The workbench assistant's tools:
{tools}

The workbench assistant's system prompt:
---
{SYSTEM}
---

The user's request:
{task['prompt'].strip()}

Use the {task['board']} board.
"""


def grade(task: dict, d: Path) -> dict:
    from .agent import ScriptedModel
    from .build import BuildPool
    from .evals import run_task
    fin = json.loads((d / "final.json").read_text())
    app = fin.get("app_cpp") or Path(fin["app_file"]).read_text()
    m = ScriptedModel([[{"type": "tool_use", "id": "b1", "name": "build_and_run",
                         "input": {"board": task["board"], "app_cpp": app, "parts": fin["parts"],
                                   **({"web": fin["web"]} if fin.get("web") else {})}}],
                       [{"type": "text", "text": "done"}]])
    m.id = "final"
    res = asyncio.run(run_task(task, m, d / "grade-work", BuildPool(slots=1)))
    log = d / "work" / "calls.jsonl"
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    builds = [c for c in calls if c["tool"] == "build_and_run"]
    return {"task": task["id"], "pass": res["pass"], "score": f"{sum(c['ok'] for c in res['checks'])}/{len(task['checks'])}",
            "tool_calls": len(calls), "builds": len(builds), "failed_builds": sum(not c["ok"] for c in builds),
            "failed_checks": [c for c in res["checks"] if not c["ok"]]}


def main(argv) -> int:
    from .evals import load_tasks
    ap = argparse.ArgumentParser(prog="simora subeval", description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["brief", "grade"])
    ap.add_argument("task")
    ap.add_argument("dir", type=Path)
    a = ap.parse_args(argv)
    tasks = [t for t in load_tasks([a.task]) if t["id"] == a.task]
    if not tasks:
        print(f"no task {a.task!r}")
        return 2
    d = a.dir.resolve()
    d.mkdir(parents=True, exist_ok=True)
    if a.what == "brief":
        text = brief(tasks[0], d)
        (d / "brief.md").write_text(text)
        print(d / "brief.md")
        return 0
    out = grade(tasks[0], d)
    (d / "grade.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out))
    return 0 if out["pass"] else 1
