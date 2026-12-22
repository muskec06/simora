# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Key matrix part: which keys are held, the mask the engines take (bit r * columns + c) and the pin roles."""
import pytest

from simora import bom, gpioparts
from simora.keypad import Keypad, roles


def test_mask_and_state():
    k = Keypad()
    k.set("5", 1); k.set("D", 1)
    assert k.mask() == (1 << (1 * 4 + 1)) | (1 << (3 * 4 + 3)) and k.state() == {"held": "5D"}
    k.set("5", 0)
    assert k.state() == {"held": "D"}
    small = Keypad({"layout": "4x3"})
    small.set("#", 1)
    assert small.mask() == 1 << (3 * 3 + 2)
    with pytest.raises(KeyError):
        small.set("A", 1)


@pytest.mark.verino
def test_roles_and_wiring():
    assert roles({"layout": "4x3"}) == {"r1": "out", "r2": "out", "r3": "out", "r4": "out",
                                       "c1": "in_pull", "c2": "in_pull", "c3": "in_pull"}
    assert gpioparts.roles({"type": "keypad"})[1]["c4"] == "in_pull"
    assert gpioparts.check({"name": "p", "type": "keypad", "pin": "x", "params": {"layout": "3x3"}}).startswith(
        "gpio part 'p': layout must be")
    b = bom.bill("esp32", [{"name": "pad", "type": "keypad"}])
    assert {i["item"] for i in b["items"]} >= {"membrane keypad 4x4"}
    cols = [w["board"] for w in b["wires"] if w["part"] == "pad" and w["pin"].startswith("C")]
    assert len(cols) == 4 and not {f"GPIO{n}" for n in range(34, 40)} & set(cols)   # no input-only pins (no pull-up)


def test_keypad_takes_the_i2c_pins_of_a_small_chip_only_when_no_part_needs_them():
    from simora import hwcatalog
    from simora.appparts import resolve_parts
    if hwcatalog.verino_dir() is None:
        pytest.skip("needs Verino")
    pad = {"name": "pad", "type": "keypad"}
    w = resolve_parts("esp32c3", [pad])
    pins = [g["pin"] for g in w["gpio"] if not g.get("onboard")]
    assert len(set(pins)) == 8 and {"GPIO4", "GPIO5"} <= set(pins) and "I2C_SDA" not in w["pins_h"]
    assert "I2C_SDA = 21;" in resolve_parts("esp32", [pad])["pins_h"]   # enough pins: I2C keeps its own
    with pytest.raises(ValueError, match="no free pin"):
        resolve_parts("esp32c3", [pad, {"name": "env", "model": "bme280", "address": 0x76}])
