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
