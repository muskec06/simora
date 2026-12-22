# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The parity kit (checks/parity.py, parity/): log parsing, verdicts, and the files that must agree. No engine, no board."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "checks"))
import parity  # noqa: E402

REFS = {"temperature_c": (22.5, 0.5)}


def log(temp=22.5, busy=700000, rounds=10, state="ok", ticks=1000, scan="68 76"):
    rows = [f"[I] PAR ds18b20 r={r} temperature_c={temp:.2f} busy_us={busy} done_us={busy + 900}" for r in range(1, rounds + 1)]
    return "\r\n".join(["[I] PAR hcsr04 r=9 distance_cm=1.0", "[I] PAR begin", f"[I] PAR clock ticks={ticks} ms=1000",
                        f"[I] PAR scan {scan}", f"[I] PAR part ds18b20 {state}", *(rows if state == "ok" else []), "[I] PAR done"]) + "\r\n"


def verdicts(board, sim=None, fitted=("ds18b20",), refs=REFS):
    rows = parity.compare(parity.parse(board), parity.parse(sim or log()), list(fitted), refs, parity.part_specs())
    return {r["what"]: r["verdict"] for r in rows}


def test_a_run_is_read_from_begin_to_done_only():
    run = parity.parse(log())
    assert "hcsr04" not in run["rows"] and len(run["rows"]["ds18b20"]) == 10 and run["scan"] == [0x68, 0x76]
    assert parity.parse(log().replace("PAR done", "")) is None
    assert parity.parse(log().replace("PAR begin", "")) is None


def test_a_damaged_line_is_a_missing_reading_not_a_crash():
    got = verdicts(log().replace("r=4 temperature_c=22.50", "r=4 tempe@@ure_c"))
    assert got["ds18b20: readings"] == "different"


@pytest.mark.parametrize("offset, verdict", [(0.9, "equal"), (-1.0, "equal"), (1.1, "different"), (-1.1, "different")])
def test_a_value_is_judged_by_datasheet_and_reference_tolerance(offset, verdict):   # 0.5 + 0.5
    assert verdicts(log(temp=22.5 + offset))["ds18b20: temperature_c"] == verdict


def test_without_a_reference_a_value_is_not_compared():
    assert verdicts(log(temp=80), refs={})["ds18b20: temperature_c"] == "not compared"


@pytest.mark.parametrize("change, what", [
    ({"busy": 760000}, "ds18b20: busy_us"), ({"rounds": 7}, "ds18b20: readings"), ({"state": "absent"}, "ds18b20: answers"),
    ({"ticks": 100}, "timer interrupts in 1 s of millis()")])
def test_each_fault_is_reported_alone(change, what):
    assert [k for k, v in verdicts(log(**change)).items() if v == "different"] == [what]


def test_an_i2c_part_must_acknowledge_and_a_stranger_is_only_noted():
    got = verdicts(log(scan="38 76"), fitted=())
    assert got["other I2C devices on the board"] == "not compared"
    parts = log().replace("part ds18b20 ok", "part ds18b20 ok\r\n[I] PAR part bmp280 absent")
    assert verdicts(parts.replace("scan 68 76", "scan 68"), fitted=("bmp280",))["I2C addresses of the fitted parts"] == "different"


def test_a_part_that_fitted_does_not_name_is_a_difference():
    assert verdicts(log(), fitted=())["ds18b20: answers"] == "different"


def test_refs():
    assert parity.parse_refs("temperature_c=-2.5+-0.5,distance_cm=50") == {"temperature_c": (-2.5, 0.5), "distance_cm": (50.0, 0.0)}
    for bad in ("temperature_c", "temperature_c=warm", "color=3"):
        with pytest.raises(SystemExit):
            parity.parse_refs(bad)


def test_every_tolerance_names_its_source_and_every_part_is_in_every_kit():
    specs = parity.part_specs()
    for s in specs.values():
        for rule in s["values"].values():
            assert ("ref" in rule) != ("is" in rule) and all(why for _, why in rule["within"])
        assert all(t["source"] for t in s.get("times", {}).values())
    for board in parity.BOARDS:
        parts = {p["name"]: p for p in parity.kit(board)["parts"]}
        assert set(parts) == set(specs)
        assert all(parts[n]["address"] == s["address"] for n, s in specs.items() if s["bus"] == "i2c")


def test_the_firmware_uses_the_kits_pins():
    app = (ROOT / "parity/app/src/app.cpp").read_text()
    part = dict(zip(("esp32c3", "esp32", "blackpill"), re.split(r"#if .*|#elif .*|#else|#endif", app)[1:4]))
    for board in parity.BOARDS:
        got = {k: eval(v, {}) for k, v in re.findall(r"(kDht|kProbe|kTrig|kEcho) = ([\d *+]+)", part[board])}   # noqa: S307
        parts = {p["name"]: p for p in parity.kit(board)["parts"]}
        want = {"kDht": parts["dht22"]["pin"], "kProbe": parts["ds18b20"]["pin"], "kTrig": parts["hcsr04"]["pins"]["trig"],
                "kEcho": parts["hcsr04"]["pins"]["echo"]}
        assert got == {k: int(p[4:]) if p.startswith("GPIO") else (ord(p[1]) - 65) * 16 + int(p[2:]) for k, p in want.items()}
    assert parity.ROUNDS == int(re.search(r"kRounds = (\d+)", app).group(1))


@pytest.mark.parametrize("board", parity.BOARDS)
def test_the_wiring_files_are_current(board):   # else: python checks/parity.py wiring
    from simora import hwcatalog
    if not hwcatalog.verino_dir():
        pytest.skip("the pin solver is Verino's (VERINO_DIR)")
    for name, text in parity.wiring_files(board).items():
        assert (ROOT / "parity" / board / name).read_text() == text


def at_the_board(tmp_path, monkeypatch, text):
    """`run` with a stand-in for Verino's hwcheck: the port gives `text`; the engine is elsewhere."""
    import hwcheck_sim
    build = tmp_path / "app/.pio/build/esp32"
    build.mkdir(parents=True)
    (build / "firmware.elf").write_bytes(b"elf")
    specs = parity.part_specs()
    monkeypatch.setattr(parity, "part_specs", lambda: specs)
    k = parity.kit("esp32")
    monkeypatch.setattr(parity, "kit", lambda board: k)
    monkeypatch.setattr(parity, "KIT", tmp_path)
    (tmp_path / "app/hwcheck.yaml").write_text((ROOT / "parity/app/hwcheck.yaml").read_text())
    hw = SimpleNamespace(serial_module=lambda: None, pick_port=lambda s, p: "/dev/fake", load_spec=lambda p: {"seconds": 60},
                         upload=lambda *a: None, capture=lambda *a, **kw: text, evaluate=lambda spec, t: [])
    monkeypatch.setattr(hwcheck_sim, "hwcheck_module", lambda: hw)
    monkeypatch.delenv("QEMU_XTENSA", raising=False)
    code = parity.at_the_board(SimpleNamespace(board="esp32", fitted="ds18b20", ref="temperature_c=22.5+-0.5", env=None, port=None,
                                               no_upload=False))
    return code, next((tmp_path / "out").iterdir())


def test_a_board_run_is_kept_and_compared_later(tmp_path, monkeypatch):
    code, run = at_the_board(tmp_path, monkeypatch, log(temp=25))
    assert code == 0 and json.loads((run / "meta.json").read_text())["source"] == "board"
    rep = parity.judge(run, run / "firmware/firmware.elf", log())
    text = (run / "REPORT.md").read_text()
    assert rep["result"] == "different" and "- ds18b20: temperature_c: 25 against 22.5" in text
    assert text.startswith("# Parity run: esp32") and "dry" not in text.lower()


def test_a_log_without_a_whole_run_is_said_so(tmp_path, monkeypatch):
    assert at_the_board(tmp_path, monkeypatch, "garbage\n")[0] == 2


def test_a_dry_run_never_claims_a_board(tmp_path, monkeypatch):
    _, run = at_the_board(tmp_path, monkeypatch, log())
    meta = json.loads((run / "meta.json").read_text())
    (run / "meta.json").write_text(json.dumps({**meta, "source": "simora"}))
    assert parity.judge(run, run / "firmware/firmware.elf", log())["result"] == "equal"
    text = (run / "REPORT.md").read_text()
    assert text.startswith("# Parity dry run") and "nothing about a real board" in text and "| Dry run | Simora |" in text


def test_the_runner_gives_the_engines_an_absolute_folder(tmp_path, monkeypatch):
    from simora.runner import Run
    (tmp_path / "s.yaml").write_text("board: {name: b, engine: renode, platform: 'stm32:STM32F411CE', uart: usart1}\n"
                                     "firmware: fw.elf\nsteps:\n  - expect: {uart: x, within: 1s}\n")
    (tmp_path / "fw.elf").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    assert Run(Path("s.yaml"), Path("out"), exe="none").uart_path.is_absolute()
