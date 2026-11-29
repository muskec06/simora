"""Boards and breakout modules from Verino's chipdata (Simora plan S3-04b).

Verino owns the facts (chipdata/boards, chipdata/modules, each with its source); Simora only offers what
it can simulate: boards whose chip runs here, modules whose chip is a Simora model, at addresses the model
answers on. No-name breakouts are offered as "<chip> breakout" from the model alone, without invented labels.
Verino is found through VERINO_DIR (default: ../verino next to this repository).
"""
import os
from pathlib import Path

import yaml

from .model import MODELS


def verino_dir() -> Path | None:
    d = Path(os.environ.get("VERINO_DIR") or Path(__file__).resolve().parents[2] / "verino")
    return d if (d / "chipdata").is_dir() else None


def model_buses() -> dict:
    out = {}
    for f in sorted(MODELS.glob("*.yaml")):
        spec = yaml.safe_load(f.read_text())
        out[spec["name"]] = spec.get("bus", {})
    return out


def board_data(verino_board: str) -> dict | None:
    root = verino_dir()
    f = root and root / "chipdata" / "boards" / f"{verino_board}.yaml"
    if not f or not f.exists():
        return None
    b = yaml.safe_load(f.read_text())
    return {"verino": verino_board, "header": b.get("header") or {}, "labels": b.get("labels") or {},
            "onboard": b.get("onboard") or [], "taken": {str(k): v for k, v in (b.get("taken") or {}).items()}}


def modules() -> list:
    """Vendor modules that Simora can simulate, then one generic breakout per I2C/SPI model."""
    buses = model_buses()
    out, problems = [], []
    root = verino_dir()
    for f in sorted((root / "chipdata" / "modules").glob("*.yaml")) if root else []:
        m = yaml.safe_load(f.read_text())
        why = module_problem(m, buses)
        if why:
            problems.append(f"{f.name}: {why}")
            continue
        out.append({"id": m["module"], "name": m["name"], "vendor": m["vendor"], "model": m["chip"], "bus": m["bus"],
                    "address": m.get("address"), "address_options": {int(k): v for k, v in
                                                                      (m.get("address_options") or {}).items()},
                    "pins": m["pins"], "signals": m.get("signals") or {}, "supply": m.get("supply")})
    for name, bus in buses.items():
        kind = next(iter(bus), None)
        addrs = (bus.get("i2c") or {}).get("addresses") or []
        out.append({"id": f"generic_{name}", "name": f"{name.upper()} breakout", "vendor": None, "model": name,
                    "bus": kind, "address": addrs[0] if addrs else None,
                    "address_options": {a: "per the board" for a in addrs[1:]}, "pins": None, "signals": {},
                    "supply": None})
    modules.problems = problems
    return out


def module_problem(m: dict, buses: dict) -> str | None:
    if m.get("chip") not in buses:
        return f"chip '{m.get('chip')}' is not a Simora model"
    if m.get("bus") not in buses[m["chip"]]:
        return f"model {m['chip']} has no {m.get('bus')} bus"
    if m["bus"] == "i2c":
        allowed = set(buses[m["chip"]]["i2c"].get("addresses") or [])
        for a in [m.get("address"), *(m.get("address_options") or {})]:
            if int(a) not in allowed:
                return f"address {int(a):#04x} is not one model {m['chip']} answers on {sorted(allowed)}"
    return None
