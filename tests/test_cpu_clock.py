# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""spikes/cpu-clock: its instructions per microsecond are those of the formula, and the scenario's `mips` decides alone where it is given."""
import re
from pathlib import Path

from simora import numicro
from simora.stm32gen import CORE_DMIPS, DMIPS_PER_MHZ, TOP_MHZ, cpu_mips

SPIKE = Path(__file__).resolve().parents[1] / "spikes" / "cpu-clock"
CORES = {"blackpill": "f4", "bluepill": "f1", "nucleo_g071rb": "g0", "nucleo_l476rg": "l4", "numaker_m032se": None}   # Verino runs each at its family's TOP_MHZ


def test_the_spikes_speeds_come_from_the_formula():
    ini = (SPIKE / "platformio.ini").read_text()
    for env, family in CORES.items():
        per, top, mhz = (DMIPS_PER_MHZ[family], cpu_mips(family), TOP_MHZ[family]) if family else (numicro.DMIPS_PER_MHZ, int(numicro.MIPS), 48)
        want = [str(int(min(top, per * f + 1e-6))) for f in (mhz, mhz / 2)]
        for name in (env, env + "_broken"):
            flags = re.search(rf"\[env:{name}\][^\[]*build_flags = (.*)", ini)[1]
            assert re.findall(r"=(\d+)", flags) == want, name


def test_the_families_top_speed_is_kept():
    assert CORE_DMIPS["f4"] == 125 and round(CORE_DMIPS["g0"], 1) == 60.8 and round(CORE_DMIPS["h7"]) == 1027
