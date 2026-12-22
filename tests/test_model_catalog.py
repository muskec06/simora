# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Every device model states its fidelity, and docs/models.md is the current table."""
from pathlib import Path

from simora.model import catalog, catalog_markdown

ROOT = Path(__file__).resolve().parents[1]


def test_every_model_states_fidelity():
    cat = catalog()
    assert len(cat) >= 24
    for m in cat:
        assert m["modelled"] and m["timing"] and m["not_modelled"], m["name"]


def test_docs_table_is_current():
    import pytest
    from simora.proof import verino_root
    if verino_root() is None:   # the Proven column counts Verino's example scenarios too
        pytest.skip("Verino is not checked out next to Simora (or VERINO_DIR): the Proven column would differ")
    doc = (ROOT / "docs" / "models.md").read_text()
    assert catalog_markdown(catalog()) in doc, "regenerate: python -m simora models --markdown"


def test_every_input_reports_the_value_it_has_before_anyone_sets_it():
    """The workbench puts its sliders there; a missing one stood at mid-range while the firmware read another value."""
    from simora.model import catalog, load
    for m in catalog():
        model = load(m["name"])
        now = model.current_inputs()
        for name, spec in model.spec.get("inputs", {}).items():
            assert name in now, f"{m['name']}.{name} has no default"
            lo, hi = spec.get("range", [float("-inf"), float("inf")])
            assert lo <= now[name] <= hi, f"{m['name']}.{name} = {now[name]} is outside {lo}..{hi}"
