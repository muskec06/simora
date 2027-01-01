# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A project zip gives the same project back, and a file that is none is refused with a reason."""
import io
import json
import os
import zipfile

import pytest

from simora import projectzip
from simora.appboards import EXAMPLE_LIST, EXAMPLES

needs_verino = pytest.mark.skipif(not os.environ.get("VERINO_DIR") or not os.environ.get("VERINO_DRIVERS_DIR"), reason="needs Verino")


def _zip(**files) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k.replace("__", "/").replace("_", "."), v)
    return buf.getvalue()


@needs_verino
def test_every_example_comes_back_the_same():
    for e in EXAMPLE_LIST:
        files = {"src/app.cpp": (EXAMPLES / e["file"]).read_text(), **{k: (EXAMPLES / v).read_text() for k, v in e.get("web", {}).items()}}
        for board in (e["boards"][0], e["boards"][-1]):
            data = projectzip.pack(board, files, e["parts"])
            assert projectzip.unpack(data) == {"board": board, "files": files, "parts": e["parts"]}
            assert data == projectzip.pack(board, files, e["parts"])


@needs_verino
def test_the_project_names_only_the_drivers_it_uses():
    e = next(e for e in EXAMPLE_LIST if e["id"] == "thermostat")
    z = zipfile.ZipFile(io.BytesIO(projectzip.pack("esp32c3", {"src/app.cpp": (EXAMPLES / e["file"]).read_text()}, e["parts"])))
    ini = z.read("platformio.ini").decode()
    assert "/drivers/sht3x" in ini and "/drivers/ssd1306" in ini and "bme280" not in ini and "[env:esp32c3]" in ini
    assert "ROOM_ADDR" in z.read("include/pins.h").decode() and {"WIRING.md", "BOM.csv", "README.md", "CMakeLists.txt"} <= set(z.namelist())


@needs_verino
def test_an_esp_project_asks_for_no_file_of_the_simulator():
    for board in ("esp32c3", "esp32", "esp32s3", "esp32c5", "esp32c6"):
        z = zipfile.ZipFile(io.BytesIO(projectzip.pack(board, {"src/app.cpp": "VR_APP() {}"}, [])))
        assert "SDKCONFIG_DEFAULTS=sdkconfig.defaults\n" in z.read("platformio.ini").decode() and "OPENETH" not in z.read("sdkconfig.defaults").decode()


META = json.dumps({"format": 1, "board": "blackpill", "parts": []})


@pytest.mark.parametrize("data, reason", [
    (b"not a zip", "no zip file"),
    (_zip(src__app_cpp="x"), "no simora.json"),
    (_zip(simora_json="{", src__app_cpp="x"), "damaged"),
    (_zip(simora_json="[]", src__app_cpp="x"), "not one"),
    (_zip(simora_json=META), "no src/app.cpp"),
    (_zip(simora_json=META.replace("blackpill", "toaster"), src__app_cpp="x"), "unknown board"),
    (_zip(simora_json=META.replace("1", "9", 1), src__app_cpp="x"), "newer"),
    (_zip(simora_json=META, src__app_cpp="x" * 2_100_000), "too much"),
    (b"x" * 2_100_000, "larger")])
def test_a_wrong_file_is_refused(data, reason):
    with pytest.raises(ValueError, match=reason):
        projectzip.unpack(data)


def test_only_sources_are_taken():
    buf = io.BytesIO(_zip(simora_json=META, src__app_cpp="int a;", include__pins_h="old"))
    with zipfile.ZipFile(buf, "a") as z:
        z.writestr("../evil.cpp", "x")
        z.writestr("src/../../evil.cpp", "x")
        z.writestr("platformio.ini", "x")
    assert projectzip.unpack(buf.getvalue())["files"] == {"src/app.cpp": "int a;"}


TONE = {"t": "signal", "part": "knob", "signal": {"offset": 1.5, "sine": {"amp": 1, "hz": 5}}}
HOT = {"t": "set", "part": "env", "input": "temperature_c", "value": 31.5}
PARTS = [{"name": "env", "model": "bme280", "address": 118}, {"name": "knob", "type": "pot"}]


@needs_verino
def test_the_inputs_come_back_and_start_the_scenario(tmp_path):
    from simora.check import check
    damp = {"t": "signal", "part": "env", "input": "humidity_pct", "signal": {"csv": "40\n50\n", "rate_hz": 10}}
    gone = {**HOT, "part": "old"}
    data = projectzip.pack("blackpill", {"src/app.cpp": "VR_APP() {}"}, PARTS, [HOT, TONE, damp, gone])
    assert projectzip.unpack(data)["inputs"] == [HOT, TONE, damp]   # not of a part that the project no longer has
    zipfile.ZipFile(io.BytesIO(data)).extractall(tmp_path)
    import yaml
    spec = yaml.safe_load((tmp_path / "sim/scenario.yaml").read_text())
    assert spec["board"]["parts"][0]["set"]["temperature_c"] == 31.5 and list(spec["steps"][0]["analog"].values()) == [TONE["signal"]]
    assert (tmp_path / "sim" / spec["board"]["parts"][0]["set"]["humidity_pct"]["file"]).read_text() == "40\n50\n"
    assert not [p for p in check(tmp_path / "sim/scenario.yaml")[-1] if "not found (build it first)" not in p]


@needs_verino
def test_the_supply_is_kept_where_the_board_models_it():
    low = {"t": "supply", "volts": 2.9}
    for board, kept in (("blackpill", True), ("esp32c6", False)):
        z = zipfile.ZipFile(io.BytesIO(projectzip.pack(board, {"src/app.cpp": "VR_APP() {}"}, [], [low])))
        assert ("supply: 2.9" in z.read("sim/scenario.yaml").decode()) == kept, board


@needs_verino
def test_an_app_that_only_the_simulators_build_runs_gets_no_scenario():
    app = "VR_APP() { vr::net::begin(); }"
    assert "sim/scenario.yaml" not in zipfile.ZipFile(io.BytesIO(projectzip.pack("esp32c3", {"src/app.cpp": app}, []))).namelist()


@pytest.mark.parametrize("inputs", ["x", [{"t": "power"}], [{"t": "set", "part": "env", "value": 1}], [{"t": "signal", "part": "knob", "signal": {"file": "/etc/passwd"}}]])
def test_wrong_inputs_are_refused(inputs):
    with pytest.raises(ValueError):
        projectzip.unpack(_zip(simora_json=json.dumps({"format": 1, "board": "blackpill", "parts": PARTS, "inputs": inputs}), src__app_cpp="x"))


def test_what_a_session_keeps():
    from types import SimpleNamespace

    from simora.keptinputs import LiveKept
    s, kept = LiveKept(), {}
    s.on_keep = lambda k, m: kept.__setitem__(k, m)
    s.gpio = {n: {"name": n, "type": t} for n, t in (("knob", "pot"), ("key", "button"), ("stick", "joystick"), ("door", "pir"))}
    s.run = SimpleNamespace(models={"env": SimpleNamespace(spec={"inputs": {"temperature_c": {}, "touch": {"type": "point"}}})})
    s._kept({"t": "input", "part": "env", "input": "temperature_c", "value": 31.5})
    s._kept({"t": "input", "part": "env", "input": "touch", "value": "1,2"})
    s._kept({"t": "input", "part": "env", "input": "temperature_c", "value": 3, "by": "room"})   # a room model's word, not the person's
    s._kept({"t": "part_input", "name": "key", "value": 1})
    s._kept({"t": "part_input", "name": "stick", "what": "x", "value": 0.5})
    s._kept({"t": "part_input", "name": "stick", "what": "press", "value": 1})
    s._kept({"t": "part_input", "name": "door", "value": 1})
    s.vdd = 3.3
    s._kept({"t": "supply", "volts": 2.9})
    assert kept.pop("supply:") == {"t": "supply", "volts": 2.9}
    s._kept({"t": "supply", "volts": 3.3})
    assert kept.pop("supply:") is None   # the board's own
    s._spec = TONE["signal"]
    s._kept({"t": "analog", "pin": "PB1", "part": "knob", "signal": "1@5Hz", "volts": 1.5})
    assert kept == {"env.temperature_c": HOT, "stick.x": {"t": "part", "name": "stick", "input": "x", "value": 0.5},
                    "door": {"t": "part", "name": "door", "value": 1}, "knob": TONE}
    s._kept({"t": "part_input", "name": "knob", "value": 0.5})   # back at the middle, as every session starts
    assert kept["knob"] is None
