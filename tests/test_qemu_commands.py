# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The commands to QEMU's GPIO channel: each has a letter of its own, and the letters are the ones the patches know."""
import re
from pathlib import Path

from simora.engines import qemu

ENGINES = Path(qemu.__file__).parent


def test_every_command_has_its_own_letter():
    """A frame of a DHT once went out with the letter of a signal, and only the full run noticed."""
    sent = {}
    for body in re.split(r"\n    def ", Path(qemu.__file__).read_text())[1:]:
        for letter in re.findall(r'(?:sendall\(|_put\(name, )f?"([A-Z]) ', body):
            sent.setdefault(letter, set()).add(body[:body.index("(")])
    assert len(sent) > 5 and {k: v for k, v in sent.items() if len(v) > 1} == {}
    known = set(re.findall(r'sscanf\(s->line, "([A-Z]) ', "".join(p.read_text(errors="replace") for p in (ENGINES / "qemu-patches").glob("*.patch"))))
    assert set(sent) <= known
    assert sent["W"] == {"arm_wave"} and sent["Y"] == {"follow"}
