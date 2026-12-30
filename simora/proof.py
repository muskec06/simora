# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""How far each device model is proven (plan S3-08a): the evidence in the repository, not a claim.

Tiers, lowest to highest:
  modelled   the model exists and states its fidelity (models/<name>.yaml), nothing runs it with a twin
  twin       a scenario that should pass runs it next to a twin that must fail (a `*-fail*` scenario on the same
             engine in a Simora spike or a Verino example, or an eval task, whose broken app `simora eval
             --selftest` must fail)
  hardware   the model was compared with the real part on a rig (`fidelity.hardware` in its yaml: board, date,
             what was compared); none yet, Verino A-12 needs the rig
Which engines ran it (QEMU for the ESP32 boards, Renode for the STM32 and i.MX RT boards) and the spikes and
tasks that did are listed, so a reader can rerun them. This reads files only: it does not run the scenarios
(CI and the selftest do).
"""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # thousands of scenarios: the C reader of the same YAML, where PyYAML has it


def verino_root() -> Path | None:
    """Verino's examples carry scenarios too (examples/<name>/sim): $VERINO_DIR, or a checkout next to Simora."""
    import os
    for d in (os.environ.get("VERINO_DIR"), ROOT.parent / "verino"):
        if d and (Path(d) / "examples").is_dir():
            return Path(d)
    return None
EVAL_ENGINE = {"blackpill": "renode", "nrf52840_dk": "renode", "esp32c5": "esp-emu", "esp32c6": "esp-emu"}   # every other eval board is an ESP32 on QEMU


def _models_of(board: dict) -> set:
    return {p["model"] for p in board.get("parts") or [] if isinstance(p, dict) and p.get("model")}


def evidence(root: Path = ROOT, verino: Path | None | bool = True) -> dict:
    """model -> {"engines": set, "by": set of "spikes/<dir>", "verino/examples/<dir>" or "evals/<task>"}
    for twin-checked runs. verino: True finds Verino (verino_root()), None or False leaves it out."""
    if verino is True:
        verino = verino_root()
    packed = Path(__file__).with_name("proof.json")   # an installed wheel has no spikes: what its checkout said (scripts/wheel.sh)
    if root == ROOT and packed.is_file():
        return {k: {"engines": set(v["engines"]), "by": set(v["by"])} for k, v in json.loads(packed.read_text()).items()}
    out: dict = {}

    def add(model, engine, by):
        e = out.setdefault(model, {"engines": set(), "by": set()})
        e["engines"].add(engine)
        e["by"].add(by)

    sims = [(s, f"spikes/{s.parent.name}") for s in sorted(root.glob("spikes/*/sim"))]
    if verino:
        sims += [(s, f"verino/examples/{s.parent.name}") for s in sorted(Path(verino).glob("examples/*/sim"))]
    for sim, label in sims:
        scenarios = []
        for f in sorted(sim.glob("scenario-*.yaml")):
            try:
                s = yaml.load(f.read_text(), Loader=LOADER) or {}
            except yaml.YAMLError:
                continue
            board = s.get("board") if isinstance(s.get("board"), dict) else {}
            scenarios.append((f.stem, board.get("engine"), _models_of(board)))
        for name, engine, models in scenarios:
            if "fail" in name or not engine:
                continue
            for m in models:   # a twin on the same engine that also has the model
                if any("fail" in n and e == engine and m in ms for n, e, ms in scenarios):
                    add(m, engine, label)
    for f in sorted((root / "simora" / "evals").glob("*.yaml")):
        t = yaml.load(f.read_text(), Loader=LOADER) or {}
        if not t.get("broken"):
            continue
        engine = EVAL_ENGINE.get(t.get("board"), "qemu")
        for p in (t.get("reference") or {}).get("parts") or []:
            if p.get("model"):
                add(p["model"], engine, f"evals/{f.stem}")
    return out


def tier(name: str, spec: dict, ev: dict) -> dict:
    hw = (spec.get("fidelity") or {}).get("hardware")
    e = ev.get(name)
    return {"tier": "hardware" if hw else "twin" if e else "modelled",
            "engines": sorted(e["engines"]) if e else [], "by": sorted(e["by"]) if e else [],
            **({"hardware": hw} if hw else {})}


def summary(p: dict) -> str:
    """One cell for docs/models.md: 'twin: qemu, renode (6)'."""
    if p["tier"] == "modelled":
        return "modelled only"
    return f"{p['tier']}: {', '.join(p['engines'])} ({len(p['by'])})"
