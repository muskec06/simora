# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""What a spike's platformio.ini names is in git: spikes/update once built only where its ignored sdkconfig.sim lay (phase 24/04)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_named_sdkconfigs_are_tracked():
    tracked = set(subprocess.run(["git", "ls-files", "spikes"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split())
    missing = []
    for ini in ROOT.glob("spikes/*/platformio.ini"):
        for names in re.findall(r"SDKCONFIG_DEFAULTS=\"?([^\s\"']+)", ini.read_text()):
            files = [f"spikes/{ini.parent.name}/{n}" for n in names.split(";") if not n.startswith(("/", "$"))]
            missing += [f for f in files if f not in tracked]
    assert not missing
