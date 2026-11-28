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
    doc = (ROOT / "docs" / "models.md").read_text()
    assert catalog_markdown(catalog()) in doc, "regenerate: python -m simora models --markdown"
