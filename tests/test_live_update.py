# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Updates over the air in a live session (simora/liveupdate.py) on a made-up flash; the real ones: checks/web_page.py update_c3, update_s3."""
import hashlib
import queue
import threading
from types import SimpleNamespace

import pytest

from simora.liveupdate import BLOCK, SHA_AT, STAYS_S, LiveUpdate, confirmed, image_id

OTADATA, FACTORY, SLOT0, SLOT1, SLOT = 0xD000, 0x10000, 0x110000, 0x210000, 0x100000


def image(word: str, size: int = 40 * BLOCK) -> bytes:
    data = b"".join(hashlib.sha256(f"{word}{k}".encode()).digest() for k in range(size // 32))
    return data[:SHA_AT] + hashlib.sha256(word.encode()).digest() + data[SHA_AT + 32:]


def entry(seq: int, state: int) -> bytes:
    return seq.to_bytes(4, "little") + b"\xff" * 20 + state.to_bytes(4, "little") + b"\0" * 4


class Board(LiveUpdate):
    def __init__(self, tmp_path, table=((1, 0, OTADATA, 2 * BLOCK, "otadata"), (0, 0, FACTORY, SLOT, "factory"), (0, 0x10, SLOT0, SLOT, "ota_0"), (0, 0x11, SLOT1, SLOT, "ota_1"))):
        self.flash = bytearray(b"\xff" * 0x310000)
        for k, (kind, sub, at, size, label) in enumerate(table):
            self.flash[0x8000 + 32 * k:0x8020 + 32 * k] = (b"\xaa\x50" + bytes([kind, sub]) + at.to_bytes(4, "little") + size.to_bytes(4, "little") + label.encode().ljust(16, b"\0") + b"\0" * 4)
        (tmp_path / "firmware.bin").write_bytes(image("one"))
        self.put(FACTORY, image("one"))
        self.stub = SimpleNamespace(routes=[], used={}, lock=threading.Lock())
        self.run = SimpleNamespace(base=tmp_path, sc={"firmware": "firmware.elf"}, vt=0.0, uart=[], services={"http": self.stub},
                                   engine=SimpleNamespace(flash_read=lambda at, n: bytes(self.flash[at:at + n])))
        self.out, self.inputs, self.said, self.cuts = tmp_path, queue.Queue(), [], 0
        self._update_setup()

    def put(self, at, data):
        self.flash[at:at + len(data)] = data

    def emit(self, m):
        self.said.append(m)

    def cut_power(self):
        self.cuts += 1

    def _coverage_ends(self, version):   # simora/livecoverage.py
        self.marks_end = version

    def offer(self, *a, **k):
        version = self.offer_update(*a, **k)
        self._offer_update(*self.inputs.get()[1:])
        return version

    def pass_time(self, s=0.05):
        self.run.vt += s
        self._update_changes()

    def start(self, at):
        self.run.uart.append((self.run.vt, f"I (90) boot: Loaded app from partition at offset {at:#x}"))
        self.pass_time()

    def states(self):
        return [(m["state"], m.get("version") or m.get("how")) for m in self.said]


def test_the_new_version_runs_and_is_kept_when_the_flash_says_so(tmp_path):
    b = Board(tmp_path)
    b.start(FACTORY)
    assert not hasattr(b, "marks_end")
    assert b.said == []   # nothing about updates before the first offer
    assert b.offer(image("two"), "/fw.bin") == 2
    b.put(SLOT0, image("two"))
    b.put(OTADATA, entry(1, 1))   # pending
    b.start(SLOT0)
    assert b.marks_end == 2   # which lines ran was told of version 1
    assert b.said[-1]["partition"] == "ota_0" and not b.said[-1]["kept"] and not b.said[-1]["went_back"]
    b.pass_time()
    assert b.states()[-1] == ("runs", 2)   # twin of the next line: pending is not kept
    b.put(OTADATA, entry(1, 2))
    b.pass_time()
    b.pass_time()
    assert b.states() == [("offered", 2), ("runs", 2), ("kept", 2)]


def test_the_old_version_after_the_new_one_is_a_way_back(tmp_path):
    b = Board(tmp_path)
    b.start(FACTORY)
    b.offer(image("two"))
    b.put(SLOT0, image("two"))
    b.start(SLOT0)
    b.start(FACTORY)
    assert b.said[-1]["went_back"] and b.said[-1]["version"] == 1


def test_the_power_goes_once_when_the_middle_of_the_image_is_written(tmp_path):
    b, new = Board(tmp_path), image("two")
    b.start(FACTORY)
    b.put(SLOT0, new)   # left there by an earlier download: no reason to cut before it is written again
    b.offer(new, interrupt="power")
    b.pass_time()
    assert b.cuts == 0
    b.put(SLOT0, b"\xff" * len(new))
    b.put(SLOT0, new[:len(new) // 2 - BLOCK])
    b.pass_time()
    assert b.cuts == 0
    b.put(SLOT0, new)
    b.pass_time()
    b.pass_time()
    assert b.cuts == 1 and b.states()[-1] == ("interrupted", "power")


@pytest.mark.parametrize("how, key", [("server", "cut_at"), ("damaged", "flip")])
def test_a_broken_answer_comes_once_and_the_old_version_goes_on(tmp_path, how, key):
    b, new = Board(tmp_path), image("two")
    b.start(FACTORY)
    b.offer(new, "/fw.bin", how)
    bad, good = b.stub.routes
    assert bad[key] == len(new) // 2 and bad["times"] == 1 and key not in good
    b.pass_time()
    assert b.states() == [("offered", 2)]
    b.stub.used[id(bad)] = 1
    b.pass_time()
    b.pass_time(STAYS_S / 2)
    assert b.states()[-1] == ("interrupted", how)
    b.pass_time(STAYS_S)
    assert b.said[-1]["after"] == "no restart" and b.said[-1]["version"] == 1


def test_what_is_refused(tmp_path):
    b = Board(tmp_path)
    b.start(FACTORY)
    for args, why in [((image("one"),), "runs already"), ((image("two", SLOT + BLOCK),), "holds"), ((image("two"), "fw.bin"), "path"), ((image("two"), "/fw.bin", "rain"), "interrupt")]:
        with pytest.raises(ValueError, match=why):
            b.offer(*args)
    one_slot = Board(tmp_path, table=((0, 0, FACTORY, SLOT, "factory"),))
    assert not one_slot.updates
    with pytest.raises(ValueError, match="takes no update"):
        one_slot.offer(image("two"))


def test_only_the_newest_entry_of_the_running_slot_counts():
    pad = b"\xff" * (BLOCK - 32)
    assert confirmed(entry(1, 2) + pad + entry(2, 1) + pad, 0, 2) and not confirmed(entry(1, 2) + pad + entry(2, 1) + pad, 1, 2)
    assert not confirmed(entry(1, 2) + pad + entry(3, 1) + pad, 0, 2)   # slot 0 again, not marked yet
    assert not confirmed(b"\xff" * 2 * BLOCK, 0, 2)
    assert image_id(image("one")) != image_id(image("two"))


def test_the_build_follows_the_app():
    from simora.bench import prepare
    app = '#include "esp_https_ota.h"\nvoid f() { esp_https_ota(nullptr); vr::net::begin({}); }'

    def env(board, text):
        return prepare(board, {"src/app.cpp": text}, {"bus": [], "gpio": [], "pins_h": "namespace pins {\n}  // namespace pins\n"}, engine=False)["env"]
    assert env("esp32c3", app) == "esp32c3_ota" and env("esp32c3", "vr::net::begin({});") == "esp32c3"
    assert env("esp32c6", app) == "esp32c6"   # esp-emulator: the flash is not to be seen while it runs
    with pytest.raises(ValueError, match="Bluetooth"):
        env("esp32c3", app + "\nvoid g() { vr::ble::begin(\"x\"); }")


@pytest.mark.verino
def test_a_saved_project_keeps_the_way_back_but_not_plain_http(tmp_path):
    import io
    import zipfile
    from simora.appboards import EXAMPLES
    from simora.projectzip import pack
    lamp = [{"name": "lamp", "type": "led"}]

    def saved(example):
        z = zipfile.ZipFile(io.BytesIO(pack("esp32c3", {"src/app.cpp": (EXAMPLES / example).read_text()}, lamp)))
        return z.read("platformio.ini").decode(), z.read("sdkconfig.defaults").decode()
    ini, sdk = saved("ota_update.cpp")
    assert "partitions_two_ota.csv" in ini and "ROLLBACK_ENABLE=y" in sdk and "ALLOW_HTTP" not in sdk
    ini, sdk = saved("http_client.cpp")
    assert "two_ota" not in ini and "ROLLBACK" not in sdk
