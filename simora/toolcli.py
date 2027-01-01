# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench assistant's tools as a command (S3-06): `simora tool <name> <args.json>`.

An agent that is not running inside the workbench (another coding agent, a model under test through its
own harness) gets the same tools the workbench's assistant has, with the same answers: board_info,
list_models, driver_api, list_modules, wire, and build_and_run. A command has no session that outlives it,
so build_and_run also takes `actions` that run on the device before it is stopped:

  {"set": {"part": "env", "input": "temperature_c", "value": 31}}   a sensor input
  {"part_input": {"part": "pot", "value": 0.25}}                    a button, PIR, pot or LDR; "input": the key of a
                                                                     keypad ("7": 1 holds, 0 lets go), a..h or byte of a
                                                                     74HC165; "input" for a
                                                                     joystick (x, y, press) or encoder (turn, press)
  {"press": {"part": "mark"}}                                        a button part (or {"pin": "PA0"})
  {"http": {"path": "/api/temp"}}                                    a browser's request to the device's server
  {"mqtt_publish": {...}}, {"modbus_set": {...}}, ...                any other tool, with its arguments
  {"wait": 2}                                                        let the firmware run

and returns the serial lines after each one. The answer is JSON on stdout; every call is appended to
<work>/calls.jsonl so a run can be counted afterwards.
"""
import asyncio
import json
import time
from pathlib import Path


STANDALONE = ("board_info", "list_models", "driver_api", "list_modules", "wire")   # tools that need no device
ACTION_FORMS = ('{"wait": 2}', '{"set": {"part": "env", "input": "temperature_c", "value": 31}} (a chip model)',
                '{"part_input": {"part": "pot", "value": 0.25, "input": "c2"}} (a simple part; input where it has several)',
                '{"press": {"part": "btn"}}', '{"http": {"path": "/"}}', '{"<any device tool>": {<its arguments>}}')


def load_args(spec: str) -> dict:
    """Args as JSON text or @file; "app_file" and "web_dir" are read into app_cpp and web."""
    a = json.loads(Path(spec[1:]).read_text() if spec.startswith("@") else (spec or "{}"))
    if "app_file" in a:
        a["app_cpp"] = Path(a.pop("app_file")).read_text()
    if "web_dir" in a:
        d = Path(a.pop("web_dir"))
        a["web"] = {"web/" + p.relative_to(d).as_posix(): p.read_text() for p in sorted(d.rglob("*")) if p.is_file()}
    return a


async def call(name: str, args: dict, work: Path) -> object:
    from .app import Bench
    from .build import BuildPool
    msgs = []
    bench = Bench(work, BuildPool(slots=1), msgs.append)
    if name != "build_and_run":
        fn = getattr(bench, "tool_" + name, None)
        if fn is None:
            return {"error": f"no tool {name!r}"}
        if name not in STANDALONE:   # a command has no device running between calls
            return {"error": f"{name} needs the running device, which a command does not keep: give it as an action "
                             f'of build_and_run, e.g. "actions": [{{"{name}": {json.dumps(args)}}}]'}
        return await fn(**args)
    actions = args.pop("actions", [])
    try:
        res = await bench.tool_build_and_run(**args)
        if res.get("ok") and bench.sess:
            done = []
            for act in actions:
                if "wait" in act:
                    lines = await bench.wait_vt(float(act["wait"]))
                elif "set" in act:
                    s = act["set"]
                    bench.sess.set(s["part"], s["input"], s["value"])
                    lines = await bench.wait_vt(2.0)
                elif "part_input" in act:
                    s = act["part_input"]
                    if not isinstance(s, dict):   # {"part_input": "mux", "input": "c2", "value": 1.5}: the flat form
                        s = {"part": s, **{k: v for k, v in act.items() if k != "part_input"}}
                    try:
                        bench.sess.part(s["part"], s["value"], s.get("input"))   # joystick x/y, keypad key, 74HC165 a..h
                    except KeyError as ex:   # a wrong name: say so instead of doing nothing
                        done.append({"action": act, "answer": f"error: {ex.args[0]}"})
                        continue
                    lines = await bench.wait_vt(1.0)
                elif "http" in act:
                    h = act["http"] if isinstance(act["http"], dict) else {"path": act["http"]}
                    done.append({"action": act, "answer": await bench.tool_http(**h)})
                    continue
                elif "press" in act:   # "PA0", "mark", or {"part": "mark"} / {"pin": "PA0"}
                    a = act["press"]
                    pressed = await (bench.tool_press(**a) if isinstance(a, dict) else bench.tool_press(a))
                    if isinstance(pressed, str):   # an error: say so instead of an empty answer
                        done.append({"action": act, "answer": pressed})
                        continue
                    lines = pressed["serial_next_1s"]
                elif len(act) == 1 and hasattr(bench, "tool_" + next(iter(act))):   # any assistant tool
                    k = next(iter(act))
                    done.append({"action": act, "answer": await getattr(bench, "tool_" + k)(**(act[k] or {}))})
                    continue
                else:
                    done.append({"action": act, "answer": f"error: unknown action {json.dumps(act)}; the actions are "
                                 + ", ".join(ACTION_FORMS)})
                    continue
                done.append({"action": act, "serial": lines, **bench.motor_states()})   # parts' state after it (motors,
                # steppers, 7-segment, 74HC595...): before, only the snapshot 3 s after start showed them
            if done:
                res["after_actions"] = done
                if "serial" not in done[-1] and (now := bench.motor_states()):   # `outputs` above is from before the actions
                    res["parts_after_actions"] = now
            if bench.sess.error:
                res["session_error"] = bench.sess.error
        return res
    finally:
        await bench.stop_session()


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="simora tool", description=__doc__.splitlines()[0])
    ap.add_argument("name", help="board_info, list_models, driver_api, list_modules, wire, build_and_run")
    ap.add_argument("args", nargs="?", default="{}", help="JSON arguments, or @file.json")
    ap.add_argument("--work", default=".simora-tool", help="working folder (builds, sessions, calls.jsonl)")
    a = ap.parse_args(argv)
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    args = load_args(a.args)
    if a.name == "build_and_run" and isinstance(args.get("app_cpp"), str):   # every build's source, for review
        src = work / "sources"
        src.mkdir(exist_ok=True)
        (src / f"{len(list(src.glob('*.cpp'))) + 1:02d}-app.cpp").write_text(args["app_cpp"])
    t0 = time.monotonic()
    try:
        out = asyncio.run(call(a.name, dict(args), work))
    except Exception as ex:   # bad arguments, a board that does not exist: the agent reads the reason
        out = {"error": f"{type(ex).__name__}: {ex}"}
    with (work / "calls.jsonl").open("a") as f:
        f.write(json.dumps({"tool": a.name, "seconds": round(time.monotonic() - t0, 1),
                            "ok": not (isinstance(out, dict) and (out.get("error") or out.get("ok") is False))
                            and not (isinstance(out, str) and out.startswith("error"))}) + "\n")
    print(out if isinstance(out, str) else json.dumps(out, indent=1))
    return 0
