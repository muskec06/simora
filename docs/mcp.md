# Local MCP server

`python -m simora mcp` serves Simora to a coding agent on the same machine over stdio (Model Context Protocol,
JSON-RPC, one message per line). Local only: no network listener, no hosted endpoint (plan S3-08c, design T-006).

## Register it in Claude Code

```bash
claude mcp add simora -- env PYTHONPATH=/path/to/simora QEMU_XTENSA=... RENODE=... python -m simora mcp
```

Use the same engine variables `simora run` needs (`. scripts/env.sh` sets them).
Builds and sessions go to `~/.cache/simora/mcp` (`--work` to change it).

## Tools

| Tool | What it does |
|---|---|
| `board_info`, `list_models`, `driver_api`, `list_modules`, `wire` | the workbench assistant's tools, same answers |
| `build_and_run` | builds the app for a board with its parts and runs it; `actions` run on the device before it stops (sensor inputs, part inputs, presses, HTTP requests, waits) and return the serial lines after each; `{"battery": {"seconds": 10}}` among them says what empties the battery; `app_file` reads the app from a path |
| `simora_run` | runs a scenario file: verdict, failed steps with hints, proof, report path |
| `simora_check` | checks a scenario file without running it |
| `simora_models` | the device models, what each models, and how far it is proven |
| `simora_bom` | parts and wiring list for a board and its parts (Markdown): what to buy, with the resistors, pull-ups and supplies the bench circuit needs, and one row per wire |

Checked end to end (2026-12-03): `build_and_run` of the NTC thermometer on the ESP32-C3 with an NTC input of
50 C answers "temperature 50.0 C"; build output stays off the protocol stream (`tests/test_mcp.py` checks that
every stdout line is a message).
