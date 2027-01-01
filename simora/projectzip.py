# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A workbench project as one zip file: to keep, to open again, and to build for the real board with PlatformIO.

The zip holds the sources, include/pins.h, a platformio.ini for this board with the drivers the app uses, WIRING.md, BOM.csv and
simora.json (board, parts and the inputs as they were left), which is what `unpack` needs next to the sources. Nothing is unpacked to disk here."""
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from .appboards import BOARDS
from .build import BASE

FORMAT = 1
MAX_BYTES, MAX_CONTENT = 2_000_000, 6_000_000   # of a zip, and of what it holds (recordings are text)
RECORDING = re.compile(r"^sim/signal-[0-9a-f]{16}\.csv$")
SOURCES = re.compile(r"^(?:src|web)/[\w./-]+$|^include/(?!pins\.h$|web_assets\.h$)[\w./-]+$")   # the generated headers come from the parts
RADIO = "CONFIG_BT_ENABLED=y\nCONFIG_BT_NIMBLE_ENABLED=y\n"   # the chip's own controller, not the simulator's

UPDATE = "CONFIG_PARTITION_TABLE_TWO_OTA=y\nCONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y\n"   # plain HTTP stays a matter of the simulator


def drivers_used(files: dict, root: Path) -> list:
    """The verino-drivers folders whose headers the sources include, with the drivers those need."""
    wanted = set(re.findall(r'#\s*include\s*[<"]([\w.-]+)[>"]', "\n".join(t for r, t in files.items() if not r.startswith("web/"))))
    libs = {p.parent.name: json.loads(p.read_text()) for p in root.glob("drivers/*/library.json")}
    by_name = {v["name"]: k for k, v in libs.items()}
    todo = [d for d in libs if any((root / "drivers" / d / "src" / h).is_file() for h in wanted)]
    out = set()
    while todo:
        if (d := todo.pop()) not in out:
            out.add(d)
            todo += [by_name[x["name"]] for x in libs[d].get("dependencies", []) if x["name"] in by_name]
    return sorted(out)


def platformio_ini(board: str, drivers: list, ota: bool = False) -> str:
    env = BOARDS[board]["env"]
    body = re.search(rf"^\[env:{re.escape(env)}\]\n(.*?)(?=^\[|^#|\Z)", (BASE / "platformio.ini").read_text(), re.M | re.S).group(1)
    keep, skip = [], False
    for line in body.rstrip().splitlines():   # without the base's own driver list and simulator options
        skip = line.startswith(("lib_deps", "build_flags = -DVR_MCUX_GPT_HZ", "build_flags = '-DVR_WIFI_SSID")) or (skip and line.startswith(" "))
        if not skip:
            keep.append(line.replace('"sdkconfig.defaults;sdkconfig.net"', "sdkconfig.defaults"))   # a real board has a radio, not QEMU's Ethernet
    if ota:
        keep.append("board_build.partitions = partitions_two_ota.csv")
    libs = ["symlink://${sysenv.VERINO_DIR}"] + [f"symlink://${{sysenv.VERINO_DRIVERS_DIR}}/drivers/{d}" for d in drivers]
    return "\n".join([f"; {BOARDS[board]['label']}, from Simora. Set VERINO_DIR and VERINO_DRIVERS_DIR to your clones of Verino and its drivers.",
                      f"[env:{env}]", *keep, "lib_deps =", *("  " + x for x in libs), "lib_ldf_mode = off",
                      "extra_scripts = pre:${sysenv.VERINO_DIR}/tools/verino_pre.py", "custom_verino_pins = off", ""])


def scenario(board: str, p: dict, wiring: dict, inputs: list, recordings: dict) -> str:
    """sim/scenario.yaml: this board and its parts with the inputs as they were left, for a run from the command line; "" where the build for
    the real board does not run in the simulator (it uses the radio there, and the i.MX RT needs another clock)."""
    import yaml
    from .appsession import session_spec
    from .keptinputs import scenario_board
    if p["net"] or p["ble"] or p["ota"] or BOARDS[board]["env"].startswith("mimxrt"):
        return ""
    spec = session_spec(board, wiring["bus"], f"../.pio/build/{BOARDS[board]['env']}/firmware.elf", wiring["gpio"], buses=p["buses"], files=p["files"])
    del spec["live"]
    steps = scenario_board(spec["board"], inputs, recordings)
    spec |= {"timeout": "20s", "steps": [*steps, {"expect": {"uart": ".", "within": "10s"}}]}
    return (f"# The {BOARDS[board]['label']} with the inputs as they were left on the page. Build first (pio run), then: python -m simora run sim/scenario.yaml\n"
            "# The last step only asks for a line in the log. Add what your app must say, for example:\n"
            "#   - expect: {uart: 'temperature 2[0-9]', within: 5s}\n" + yaml.safe_dump(spec, sort_keys=False))


def pack(board: str, files: dict, parts: list, inputs: list | None = None, timing: str | None = None) -> bytes:
    import os
    from . import bom
    from .appparts import resolve_parts
    from .bench import prepare
    label, env = BOARDS[board]["label"], BOARDS[board]["env"]
    from .keptinputs import checked
    wiring = resolve_parts(board, parts)
    p = prepare(board, {r: t for r, t in files.items() if SOURCES.match(r)}, wiring, engine=False)
    names = {str(q.get("name")) for q in parts}
    inputs = [m for m in checked(inputs or []) if m["t"] == "supply" or (m.get("name") or m.get("part")) in names]
    recordings = {m["signal"]["csv"]: f"signal-{hashlib.sha256(m['signal']['csv'].encode()).hexdigest()[:16]}.csv" for m in inputs if "csv" in m.get("signal", {})}
    bill = bom.bill(board, parts)
    out = dict(p["files"])
    out["platformio.ini"] = platformio_ini(board, drivers_used(files, Path(os.environ.get("VERINO_DRIVERS_DIR", ""))), p["ota"])
    if "espidf" in out["platformio.ini"]:
        out["CMakeLists.txt"] = (BASE / "CMakeLists.txt").read_text()
        out["sdkconfig.defaults"] = (BASE / "sdkconfig.defaults").read_text() + (RADIO if p["ble"] else "") + (UPDATE if p["ota"] else "")
        out["src/CMakeLists.txt"] = (BASE / "src" / "CMakeLists.txt").read_text()
        if any(q.get("model") == "w5500" for q in parts):
            out["src/idf_component.yml"] = (BASE / "src" / "idf_component.yml").read_text()
    out["WIRING.md"], out["BOM.csv"] = bom.markdown(bill), bom.items_csv(bill)
    out["simora.json"] = json.dumps({"format": FORMAT, "board": board, "parts": parts, **({"timing": "strict"} if timing == "strict" else {}), **({"inputs": [_with_file(m, recordings) for m in inputs]} if inputs else {})}, indent=1) + "\n"
    out |= {f"sim/{name}": text for text, name in recordings.items()}
    if text := scenario(board, p, wiring, inputs, recordings):
        out["sim/scenario.yaml"] = text
    out["README.md"] = (f"# Project for the {label}\n\nMade with Simora, which runs apps on simulated boards. Nothing here has been tried on a real one: check the wiring (WIRING.md) before you power it.\n\n"
                        "- Open it again: Open at the top of the Simora workbench, then this zip file.\n"
                        "- Build it: set VERINO_DIR and VERINO_DRIVERS_DIR to your clones of Verino and its drivers, then `pio run`.\n"
                        + ("- Run it in Simora from the command line, with the sensors as you left them: `pio run`, then `python -m simora run sim/scenario.yaml`.\n" if "sim/scenario.yaml" in out else "") +
                        (f"- Put it on the board: `pio run -e {env} -t upload`.\n" if not env.startswith("numaker") else
                           f"- Put it on the board: `.pio/build/{env}/firmware.bin` with Nuvoton's own programming tool, through the board's Nu-Link2-Me. This PlatformIO platform has no upload yet.\n"))
    if p["net"] and "WIFI" in out["src/app.cpp"]:
        out["README.md"] += "- Wi-Fi: set VR_WIFI_SSID and VR_WIFI_PASSWORD (see the app's first lines); the simulator has its own access point or uses Ethernet in its place.\n"
    if p["ota"]:
        out["README.md"] += "- Updates: this build refuses an update over plain HTTP, which only the simulator's build allows. Use an https address and your server's certificate.\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in sorted(out.items()):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)   # the same project gives the same bytes
    if len(buf.getvalue()) > MAX_BYTES or sum(len(t.encode()) for t in out.values()) > MAX_CONTENT:
        raise ValueError("the recordings are too long for a project file (2 MB): use a shorter one, or stop the signal before you save")
    return buf.getvalue()


def _with_file(m: dict, recordings: dict) -> dict:
    s = m.get("signal", {})
    return {**m, "signal": {**{k: v for k, v in s.items() if k != "csv"}, "file": "sim/" + recordings[s["csv"]]}} if "csv" in s else m


def unpack(data: bytes) -> dict:
    """{board, files, parts, inputs when it keeps some} of a project zip; ValueError with a reason a person understands."""
    if len(data) > MAX_BYTES:
        raise ValueError("the file is larger than 2 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
            size = [sum(i.file_size for n, i in infos.items() if bool(RECORDING.match(n)) == rec) for rec in (False, True)]
            if len(infos) > 200 or size[0] > MAX_BYTES or sum(size) > MAX_CONTENT:
                raise ValueError("the project holds too much")
            if "simora.json" not in infos:
                raise ValueError("this is no Simora project: it has no simora.json")
            meta = json.loads(z.read("simora.json"))
            files = {n: z.read(n).decode() for n in infos if SOURCES.match(n) and ".." not in n.split("/") and n not in ("src/CMakeLists.txt", "src/idf_component.yml")}
            recordings = {n: z.read(n).decode() for n in infos if RECORDING.match(n)}
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, RuntimeError, NotImplementedError, EOFError) as ex:
        raise ValueError(f"the file is damaged or no zip file ({type(ex).__name__})") from None
    if not isinstance(meta, dict) or not isinstance(meta.get("format"), int):
        raise ValueError("this is no Simora project: its simora.json is not one")
    board, parts = meta.get("board"), meta.get("parts")
    if meta["format"] > FORMAT:
        raise ValueError("the project comes from a newer Simora")
    if board not in BOARDS:
        raise ValueError(f"unknown board {board!r}")
    if "src/app.cpp" not in files or not isinstance(parts, list) or not all(isinstance(p, dict) and isinstance(p.get("name"), str) for p in parts):
        raise ValueError("the project has no src/app.cpp or no list of parts")
    from .keptinputs import checked
    inputs = checked(meta.get("inputs", []))
    for m in inputs:
        if "file" in m.get("signal", {}):
            if (name := m["signal"].pop("file")) not in recordings:
                raise ValueError(f"the recording {str(name)[:60]!r} is missing")
            m["signal"]["csv"] = recordings[name]
    return {"board": board, "files": files, "parts": parts, **({"timing": "strict"} if meta.get("timing") == "strict" else {}), **({"inputs": inputs} if inputs else {})}
