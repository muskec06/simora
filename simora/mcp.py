# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora mcp`: a local MCP server on stdio (design T-006, plan S3-08c), for a coding agent on this machine.

It speaks the Model Context Protocol's JSON-RPC over stdin/stdout (one message per line) and offers:
  - the workbench assistant's tools that work without a page (simora/toolcli.py, the same answers):
    board_info, list_models, driver_api, list_modules, wire, build_and_run (with `actions` that run on the
    device before it stops, and `app_file` to read the app from a file);
  - simora_run (a scenario file -> the report's verdict, failed steps with hints, proof),
    simora_check (a scenario file -> its problems), simora_models (the device models and their proof) and
    simora_bom (parts and wiring list).
Local only: no network listener, no hosted endpoint. Builds and engines write to stdout; the protocol keeps
its own copy of the real stdout and everything else goes to stderr, so nothing corrupts the messages.
Register it in Claude Code with:  claude mcp add simora -- env PYTHONPATH=<repo> python -m simora mcp
"""
import asyncio
import json
import os
import sys
from pathlib import Path

PROTOCOL = "2025-06-18"
WORKBENCH = ("board_info", "list_models", "driver_api", "list_modules", "wire", "build_and_run")
ACTIONS = {"type": "array", "items": {"type": "object"}, "description":
           "build_and_run only: run on the device before it stops, each returns the serial lines after it: "
           '{"set": {"part", "input", "value"}}, {"part_input": {"part", "value", "input"?}}, '
           '{"press": {"part"}}, {"http": {"path"}}, {"wait": seconds}, or any workbench tool by name'}


def tools() -> list:
    from .agent import TOOLS
    out = []
    for t in TOOLS:
        if t["name"] not in WORKBENCH:
            continue
        schema = json.loads(json.dumps(t["input_schema"]))
        if t["name"] == "build_and_run":
            schema.setdefault("properties", {})["actions"] = ACTIONS
            schema["properties"]["app_file"] = {"type": "string", "description": "path of app.cpp instead of app_cpp"}
            schema["required"] = [r for r in schema.get("required", []) if r != "app_cpp"]
        out.append({"name": t["name"], "description": t["description"], "inputSchema": schema})
    path = {"type": "object", "properties": {"scenario": {"type": "string", "description": "scenario YAML path"}},
            "required": ["scenario"]}
    out += [
        {"name": "simora_run", "description": "Runs a Simora scenario file (firmware on a simulated board) and "
         "returns the verdict, the failed steps with hints, the proof section and the report path.",
         "inputSchema": path},
        {"name": "simora_check", "description": "Checks a scenario file without running it; returns its problems.",
         "inputSchema": path},
        {"name": "simora_models", "description": "Lists the device models: bus, inputs, what is and is not "
         "modelled, and how far each is proven (twin-checked on which engines).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "simora_bom", "description": "Parts and wiring list for a workbench board and its parts: what to "
         "buy (with the series resistors, pull-ups and supplies the real circuit needs) and one row per wire, as "
         "Markdown. Parts as for build_and_run.",
         "inputSchema": {"type": "object", "properties": {"board": {"type": "string"},
                                                         "parts": {"type": "array", "items": {"type": "object"}}},
                         "required": ["board", "parts"]}},
    ]
    return out


def call_tool(name: str, args: dict, work: Path) -> object:
    if name == "simora_models":
        from .model import catalog
        return [{k: m[k] for k in ("name", "bus", "inputs", "modelled", "not_modelled")} |
                {"proof": m["proof"]["tier"], "engines": m["proof"]["engines"]} for m in catalog()]
    if name == "simora_bom":
        from . import bom
        return bom.markdown(bom.bill(args["board"], args.get("parts") or []))
    if name == "simora_check":
        from .check import check
        _, _, problems = check(Path(args["scenario"]).resolve())
        return {"ok": not problems, "problems": problems}
    if name == "simora_run":
        from .runner import run
        sc = Path(args["scenario"]).resolve()
        out = sc.parent / ".simora" / sc.stem
        rep = run(sc, out)
        return {"result": rep["result"], "error": rep.get("error"), "time_virtual_s": rep.get("time_virtual_s"),
                "failed": [{"n": s["n"], "step": s["step"], "hint": s.get("hint")}
                           for s in rep.get("steps", []) if s["result"] == "fail"],
                "proof": rep.get("proof"), "uart_tail": rep.get("uart_tail"), "report": str(out / "report.json")}
    if name in WORKBENCH:
        from .toolcli import call, load_args
        a = dict(args)
        if "app_file" in a or "web_dir" in a:
            a = load_args(json.dumps(a))
        return asyncio.run(call(name, a, work))
    raise KeyError(f"no tool {name!r}")


def handle(msg: dict, work: Path) -> dict | None:
    """One JSON-RPC message -> its answer (None for a notification)."""
    mid, method = msg.get("id"), msg.get("method")
    if mid is None:
        return None   # notifications/initialized and the like
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": (msg.get("params") or {}).get("protocolVersion", PROTOCOL),
            "capabilities": {"tools": {}}, "serverInfo": {"name": "simora", "version": _version()}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tools()}}
    if method == "tools/call":
        p = msg.get("params") or {}
        try:
            out = call_tool(p.get("name", ""), p.get("arguments") or {}, work)
            text = out if isinstance(out, str) else json.dumps(out, indent=1)
            bad = isinstance(out, dict) and bool(out.get("error"))
        except Exception as ex:   # a wrong path, a board that does not exist: the agent reads the reason
            text, bad = f"{type(ex).__name__}: {ex}", True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": bad}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method!r}"}}


def _version() -> str:
    from . import __version__
    return __version__


def main(work: Path | None = None) -> int:
    work = (work or Path.home() / ".cache" / "simora" / "mcp").resolve()
    work.mkdir(parents=True, exist_ok=True)
    proto = os.fdopen(os.dup(1), "w", buffering=1)   # the protocol's own stdout
    os.dup2(2, 1)                                    # builds, engines and prints go to stderr
    sys.stdout = sys.stderr
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            proto.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            continue
        answer = handle(msg, work)
        if answer is not None:
            proto.write(json.dumps(answer) + "\n")
    return 0
