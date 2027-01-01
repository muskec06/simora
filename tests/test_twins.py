# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Every failing twin under spikes/ finds its passing scenario by name, as checks/verino_examples.py looks for it."""
from pathlib import Path

SPIKES = Path(__file__).resolve().parents[1] / "spikes"


def test_every_twin_has_a_scenario_beside_it():
    alone = []
    for twin in SPIKES.glob("*/sim/scenario-*-fail.yaml"):
        stem = twin.name[len("scenario-"):-len("-fail.yaml")]
        words = stem.split("-")
        names = [f"scenario-{'-'.join(words[:n])}.yaml" for n in range(len(words), 0, -1)] + [f"scenario-{stem}-lenient.yaml", "scenario.yaml"]
        if not any((twin.parent / n).exists() for n in names):
            alone.append(f"{twin.parent.parent.name}/{twin.name}")
    assert alone == []
