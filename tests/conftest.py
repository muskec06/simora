# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`@pytest.mark.verino`: the test needs a Verino checkout (../verino or VERINO_DIR) and is skipped without one."""
import pytest

from simora import hwcatalog


def pytest_configure(config):
    config.addinivalue_line("markers", "verino: needs a Verino checkout; skipped without one (CI has none, T-019)")


def pytest_collection_modifyitems(items):
    if hwcatalog.verino_dir() is None:
        for item in items:
            if item.get_closest_marker("verino"):
                item.add_marker(pytest.mark.skip(reason="no Verino checkout (VERINO_DIR)"))
