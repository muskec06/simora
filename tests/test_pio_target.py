# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PlatformIO's target `simulate`: which files it runs, what it takes for right, and what `simora init` leaves for it."""
import json
import os
import sys
from pathlib import Path

import pytest

from simora import init
from simora.numicro import part
from simora.pio.simulate import scenarios, simulate, verdict


def write(sim: Path, name: str, firmware: str):
    sim.mkdir(exist_ok=True)
    (sim / name).write_text(f"board: b.yaml\nfirmware: {firmware}\nsteps: []\n")


def test_an_environment_runs_its_own_scenarios(tmp_path):
    write(tmp_path, "scenario-a.yaml", "../.pio/build/a/firmware.elf")
    write(tmp_path, "scenario-b.yaml", "'../.pio/build/b/firmware.elf'")
    write(tmp_path, "scenario-any.yaml", "../out/firmware.elf")
    assert [f.name for f in scenarios(tmp_path, "a")] == ["scenario-a.yaml", "scenario-any.yaml"]


@pytest.mark.parametrize("name, code, right", [("scenario", 0, True), ("scenario", 1, False), ("scenario", 2, False), ("scenario-fail", 1, True), ("scenario-fail", 0, False), ("scenario-fail", 2, False)])
def test_a_twin_must_fail_and_must_run(name, code, right):
    assert verdict(Path(f"{name}.yaml"), code)[0] is right


def test_an_environment_without_a_scenario_is_an_error(tmp_path):
    said = []
    assert simulate(tmp_path, "a", {}, said.append) == 1 and "simora init -e a" in said[0]


def test_init_notes_where_simora_is_and_never_writes_over(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("RENODE", "/r/renode")
    (tmp_path / "sim").mkdir()
    (tmp_path / "platformio.ini").write_text("[env:a]\n")
    assert "extra_scripts = post:sim/simora_pio.py" in init.pio_link(tmp_path)
    home = json.loads((tmp_path / "cache/simora/pio.json").read_text())
    assert home["python"] == sys.executable and (Path(home["root"]) / "simora/pio/simulate.py").exists() and home["engines"]["RENODE"] == "/r/renode"
    link = tmp_path / "sim" / "simora_pio.py"
    assert str(home["root"]) not in link.read_text()
    compile(link.read_text(), "simora_pio.py", "exec")
    link.write_text("mine")
    (tmp_path / "platformio.ini").write_text("[env:a]\nextra_scripts = post:sim/simora_pio.py\n")
    assert init.pio_link(tmp_path) == "" and link.read_text() == "mine"


def test_the_boards_have_the_memory_of_their_chip():
    for f in (Path(init.__file__).parent / "pio/numicro/boards").glob("*.json"):
        b = json.loads(f.read_text())
        p = part(b["build"]["mcu"])
        assert (b["upload"]["maximum_size"], b["upload"]["maximum_ram_size"]) == (p["flash"], p["ram"]), f.name


def test_a_platform_used_by_a_link_has_its_board_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PLATFORMIO_CORE_DIR", str(tmp_path))
    (tmp_path / "platforms").mkdir()
    folder = Path(init.__file__).parent / "pio/numicro"
    (tmp_path / "platforms/numicro.pio-link").write_text(json.dumps({"cwd": "/", "spec": {"uri": f"symlink://{folder}"}}))
    assert init._board_file(tmp_path, "numaker_m032se")["build"]["mcu"] == "m032se3ae"


@pytest.mark.verino
def test_verino_has_the_same_nuvoton_platform():
    """T-055: Verino carries it under Apache-2.0. Only the first line, the licence and the description differ."""
    ours = Path(init.__file__).parent / "pio/numicro"
    theirs = Path(os.environ.get("VERINO_DIR") or Path(__file__).parents[2] / "verino") / "tools/platformio/numicro"

    def files(folder):
        return {str(f.relative_to(folder)): f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts}

    a, b = files(ours), files(theirs)
    assert a.keys() == b.keys()
    for name, f in a.items():
        x, y = f.read_text(), b[name].read_text()
        if name == "platform.json":
            x, y = json.loads(x), json.loads(y)
            assert y["license"] == "Apache-2.0"
            for d in (x, y):
                del d["license"], d["description"]
        elif name.endswith(".py"):
            assert "Apache-2.0" in y.split("\n", 1)[0]
            x, y = x.split("\n", 1)[1], y.split("\n", 1)[1]
        assert x == y, name
