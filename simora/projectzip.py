# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A workbench project as one zip file: to keep, to open again, and to build for the real board with PlatformIO.

The zip holds the sources, include/pins.h, a platformio.ini for this board with the drivers the app uses, WIRING.md, BOM.csv and
simora.json (board and parts), which is what `unpack` needs next to the sources. Nothing is unpacked to disk here."""
import io
import json
import re
import zipfile
from pathlib import Path

from .appboards import BOARDS
from .build import BASE

FORMAT = 1
MAX_BYTES = 2_000_000   # of a zip, and of what it holds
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


def pack(board: str, files: dict, parts: list) -> bytes:
    import os
    from . import bom
    from .appparts import resolve_parts
    from .bench import prepare
    label, env = BOARDS[board]["label"], BOARDS[board]["env"]
    p = prepare(board, {r: t for r, t in files.items() if SOURCES.match(r)}, resolve_parts(board, parts), engine=False)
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
    out["simora.json"] = json.dumps({"format": FORMAT, "board": board, "parts": parts}, indent=1) + "\n"
    out["README.md"] = (f"# Project for the {label}\n\nMade with Simora, which runs apps on simulated boards. Nothing here has been tried on a real one: check the wiring (WIRING.md) before you power it.\n\n"
                        "- Open it again: Open at the top of the Simora workbench, then this zip file.\n"
                        "- Build it: set VERINO_DIR and VERINO_DRIVERS_DIR to your clones of Verino and its drivers, then `pio run`.\n"
                        f"- Put it on the board: `pio run -e {env} -t upload`.\n")
    if p["net"] and "WIFI" in out["src/app.cpp"]:
        out["README.md"] += "- Wi-Fi: set VR_WIFI_SSID and VR_WIFI_PASSWORD (see the app's first lines); the simulator has its own access point or uses Ethernet in its place.\n"
    if p["ota"]:
        out["README.md"] += "- Updates: this build refuses an update over plain HTTP, which only the simulator's build allows. Use an https address and your server's certificate.\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in sorted(out.items()):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text)   # the same project gives the same bytes
    return buf.getvalue()


def unpack(data: bytes) -> dict:
    """{board, files, parts} of a project zip; ValueError with a reason a person understands."""
    if len(data) > MAX_BYTES:
        raise ValueError("the file is larger than 2 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
            if len(infos) > 200 or sum(i.file_size for i in infos.values()) > MAX_BYTES:
                raise ValueError("the project holds too much")
            if "simora.json" not in infos:
                raise ValueError("this is no Simora project: it has no simora.json")
            meta = json.loads(z.read("simora.json"))
            files = {n: z.read(n).decode() for n in infos if SOURCES.match(n) and ".." not in n.split("/") and n not in ("src/CMakeLists.txt", "src/idf_component.yml")}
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
    return {"board": board, "files": files, "parts": parts}
