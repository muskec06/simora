# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Buses through the vendors' own drivers (phase 31/02): what the DMA models share, and the generated table."""
import re
from pathlib import Path

from simora.engines import renode

ROOT = Path(__file__).resolve().parent.parent


def test_the_dma_models_carry_the_shared_text(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    for path in (renode.STM32F4_DMA, renode.STM32_CHANNEL_DMA):
        merged = renode.model_file(path)
        assert merged != path and merged.read_text().count("internal static class SimoraDmaAsk") == 1
    assert renode.model_file(renode.STM32_DMA_ASK) == renode.STM32_DMA_ASK


def test_who_asks_the_dma_has_the_methods_it_looks_for():
    for path in (renode.STM32_I2C, renode.STM32_I2C_V2, renode.STM32_TIMER):
        text = path.read_text()
        assert "public bool DmaAsks(bool toPeripheral, long offset)" in text and "public void DmaLast()" in text


def test_the_table_has_a_column_for_every_board_and_every_board_a_twin():
    sims = ROOT / "spikes" / "own-stm32" / "sim"
    good = [f for f in sorted(sims.glob("scenario-hal_*.yaml")) if not f.stem.endswith("-fail")]
    assert good and all((sims / f"{f.stem}-fail.yaml").exists() for f in good)
    text = (ROOT / "docs" / "drivers.md").read_text()
    header = re.search(r"^\| Bus \| How \|(.*)\|$", text, re.M)[1]
    assert len(header.split("|")) == len(good) and "**no**" not in text
