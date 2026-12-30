# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Proof tiers (simora/proof.py): read from spikes and eval tasks, never claimed by hand."""
from pathlib import Path

import yaml

from simora.model import catalog
from simora.proof import evidence, summary, tier


def _scenario(d: Path, name: str, engine: str, model: str):
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.yaml").write_text(yaml.safe_dump({"board": {"engine": engine, "parts": [{"name": "x", "model": model}]}}))


def test_a_twin_on_the_same_engine_proves_a_model(tmp_path):
    _scenario(tmp_path / "spikes/a/sim", "scenario-esp32", "qemu", "sht3x")
    _scenario(tmp_path / "spikes/a/sim", "scenario-esp32-fail", "qemu", "sht3x")
    _scenario(tmp_path / "spikes/b/sim", "scenario-blackpill", "renode", "sht3x")    # no twin: no proof
    _scenario(tmp_path / "spikes/c/sim", "scenario-blackpill", "renode", "bme280")
    _scenario(tmp_path / "spikes/c/sim", "scenario-esp32-fail", "qemu", "bme280")   # twin on another engine
    (tmp_path / "simora/evals").mkdir(parents=True)
    (tmp_path / "simora/evals/t.yaml").write_text(yaml.safe_dump(
        {"board": "blackpill", "broken": "x", "reference": {"parts": [{"name": "e", "model": "aht20"}]}}))
    ev = evidence(tmp_path, verino=None)
    assert ev["sht3x"] == {"engines": {"qemu"}, "by": {"spikes/a"}}
    assert "bme280" not in ev
    assert ev["aht20"] == {"engines": {"renode"}, "by": {"evals/t"}}
    assert tier("bme280", {}, ev)["tier"] == "modelled"
    hw = tier("aht20", {"fidelity": {"hardware": {"board": "esp32c3 devkit", "date": "2027-01-01"}}}, ev)
    assert hw["tier"] == "hardware" and summary(hw) == "hardware: renode (1)"


def test_the_catalog_states_every_models_proof():
    cat = catalog()
    assert all(m["proof"]["tier"] in ("modelled", "twin", "hardware") for m in cat)
    twins = [m for m in cat if m["proof"]["tier"] == "twin"]
    assert len(twins) >= 30 and all(m["proof"]["engines"] and m["proof"]["by"] for m in twins)


def test_verino_examples_count_when_verino_is_there(tmp_path):
    _scenario(tmp_path / "v/examples/sdlog/sim", "scenario-esp32c3", "qemu", "sdcard")
    _scenario(tmp_path / "v/examples/sdlog/sim", "scenario-esp32c3-fail", "qemu", "sdcard")
    (tmp_path / "s").mkdir()
    assert evidence(tmp_path / "s", verino=tmp_path / "v")["sdcard"]["by"] == {"verino/examples/sdlog"}
    assert "sdcard" not in evidence(tmp_path / "s", verino=None)


def test_a_report_says_what_its_pass_cannot_vouch_for():
    from simora.runner import run_proof
    M = lambda name, strict=True, hw=None: type("M", (), {"strict": strict, "spec": {
        "name": name, **({"fidelity": {"hardware": hw}} if hw else {})}})()
    assert run_proof({"env": M("sht3x")}) == {"proven": True}
    p = run_proof({"env": M("sht3x", strict=False), "tft": M("no-twin-yet"), "x": M("nosuch", hw={"board": "b"})})
    assert p == {"proven": False, "lenient": ["env"], "unchecked": {"tft": "no-twin-yet"}}


def test_the_page_does_not_wait_for_the_evidence(monkeypatch):
    """Reading every scenario took 6 to 8 s for each page that opened, and the server answered nobody meanwhile."""
    from simora import appboards, proof, runner

    def read(*a, **k):
        raise AssertionError("the evidence was read")
    monkeypatch.setattr(proof, "evidence", read)
    assert len(appboards.catalog()["models"]) > 50
    assert runner.run_proof({}) == {"proven": True}
