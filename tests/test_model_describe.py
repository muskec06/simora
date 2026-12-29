# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora models NAME`: the line that it shows is one that the scenario format takes."""
import re

import pytest
import yaml

from simora.check import check
from simora.model import MODELS, describe


@pytest.mark.parametrize("name", sorted(f.stem for f in MODELS.glob("*.yaml")))
def test_the_line_shown_is_a_line_for_a_scenario(name, tmp_path):
    line = next(x for x in describe(name).splitlines() if x.strip().startswith("- {"))
    part = yaml.safe_load(line)[0]
    (tmp_path / "a.elf").write_bytes(b"")
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump({"board": {"name": "b", "engine": "qemu", "machine": "esp32c3", "parts": [part]}, "firmware": "a.elf",
                                 "steps": [{"expect": {"uart": "x", "within": "1s"}}]}))
    problems = [p for p in check(f)[2] if re.search(r"parts|model|my_", str(p))]
    assert not problems, problems


def test_a_wrong_name_is_answered_with_the_nearest():
    with pytest.raises(KeyError, match="dht11, dht22"):
        describe("dht")


@pytest.mark.parametrize("name, line", [("mpu6050", "0x68 at register 0x75"), ("mpu6500", "0x70 at register 0x75"), ("mpu9250", "0x71 at register 0x75"),
                                        ("bme280", "0x60 at register 0xD0"), ("vl53l0x", "0xEE at register 0xC0")])
def test_the_identity_that_a_firmware_reads_is_shown(name, line):
    assert line in describe(name)
    assert "identity" not in describe("aht20")
