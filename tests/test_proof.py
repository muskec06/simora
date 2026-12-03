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
    ev = evidence(tmp_path)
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
