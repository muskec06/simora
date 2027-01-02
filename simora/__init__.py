# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Simora: run unchanged firmware on simulated boards (prototype, stage S0)."""
from pathlib import Path

__version__ = "0.14.0"


def data(name: str) -> Path:
    """The folder `models`, `schemas` or `docs`: in the package when it was installed from a wheel (scripts/wheel.sh), beside it in a checkout."""
    here = Path(__file__).resolve().parent
    return here / name if (here / name).is_dir() else here.parent / name
