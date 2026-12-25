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
