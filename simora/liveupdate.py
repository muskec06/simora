# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""An update over the air in a live session (phase 26/03; a part of live.LiveSession): the session's HTTP server offers a new firmware image, the
download can be interrupted once, and `update` messages say which version runs after each start.

Nothing here trusts the firmware's own words: the bootloader says which partition it starts, and the flash says what is in it and whether the
new version was marked valid (ESP-IDF's otadata). ESP32, S3 and C3 on QEMU, which writes its flash file while it runs."""
import re
from pathlib import Path

from .flashfill import partitions

INTERRUPTS = ("none", "power", "server", "damaged")   # once, in the middle of the image; the next download is whole
STARTS = re.compile(r"Loaded app from partition at offset (0x[0-9a-fA-F]+)")
SHA_AT, SHA_LEN = 176, 32          # esp_app_desc_t.app_elf_sha256 in an app image: 24 + 8 bytes of headers, 144 bytes into the descriptor
OTA_ENTRY, VALID = 32, 2           # esp_ota_select_entry_t: sequence number, label, state, CRC; ESP_OTA_IMG_VALID
STAYS_S = 1.5                      # after a broken image: without a restart in this time the old version went on (most apps ask again after a few seconds)
BLOCK = 4096


def image_id(image: bytes) -> bytes:
    """What tells one build from another: the SHA-256 of its ELF file, which ESP-IDF puts into the image."""
    return image[SHA_AT:SHA_AT + SHA_LEN]


def confirmed(otadata: bytes, slot: int, slots: int) -> bool:
    """Whether the image in update slot `slot` was marked valid; otadata holds two entries, one in each flash sector."""
    entries = [otadata[k * BLOCK:k * BLOCK + OTA_ENTRY] for k in range(2)]
    found = [(seq, int.from_bytes(e[24:28], "little")) for e in entries
             if 0 < (seq := int.from_bytes(e[:4], "little")) < 0xFFFFFFFF and (seq - 1) % slots == slot]
    return bool(found) and max(found)[1] == VALID


class LiveUpdate:
    _versions = None   # image id -> version number, once the session's app can update itself
    _table = ()        # the flash's partitions
    _offer = None      # the interruption that has not happened yet
    _runs = None       # {"version", "slot", "kept"} of the running image
    _start_n = 0       # UART lines read for the bootloader's
    _still_at = None   # when to say that the old version went on

    def _update_setup(self):
        """Called when the engine runs: can this app take an update here, and which image is version 1."""
        read, firmware = getattr(self.run.engine, "flash_read", None), (Path(self.run.base) / self.run.sc["firmware"]).with_name("firmware.bin")
        if not read or "http" not in self.run.services or not firmware.is_file():
            return
        table = partitions(read(0, 0x11000))
        if sum(kind == 0 and sub & 0x10 for _, _, kind, sub, _ in table) >= 2:
            self._table, self._versions = table, {image_id(firmware.read_bytes()): 1}

    @property
    def updates(self) -> bool:
        return self._versions is not None

    def offer_update(self, image: bytes, path: str = "/fw.bin", interrupt: str = "none") -> int:
        """The session's server answers GET `path` with this image from now on; returns its version number."""
        if not self.updates:
            raise ValueError("this app takes no update here: it needs ESP-IDF's OTA (esp_https_ota.h) and a network, on an ESP32, ESP32-S3 or ESP32-C3")
        if interrupt not in INTERRUPTS:
            raise ValueError(f"interrupt {interrupt!r}: {', '.join(INTERRUPTS)}")
        if not re.fullmatch(r"/[\w./-]*", str(path)):
            raise ValueError("path: starts with / and has only letters, digits, . _ - and /")
        room = min(size for _, size, kind, sub, _ in self._table if kind == 0 and sub & 0x10)
        if len(image) > room:
            raise ValueError(f"the new image has {len(image)} bytes, an update slot of this flash holds {room}")
        known = image_id(image)
        if self._runs and self._versions.get(known) == self._runs["version"]:
            raise ValueError(f"this is the code that runs already (version {self._runs['version']}): change something first")
        version = self._versions.setdefault(known, len(self._versions) + 1)
        file = self.out / f"update-{version}.bin"
        file.write_bytes(image)
        self.inputs.put(("offer", version, file, str(path), interrupt))
        return version

    def _offer_update(self, version: int, file: Path, path: str, interrupt: str):   # in the session's thread
        half = file.stat().st_size // 2
        good = {"method": "GET", "path": path, "file": str(file), "type": "application/octet-stream"}
        once = {"server": dict(good, times=1, cut_at=half), "damaged": dict(good, times=1, flip=half)}.get(interrupt)
        stub = self.run.services["http"]
        with stub.lock:
            stub.routes = [r for r in stub.routes if (r.get("method", "GET"), r["path"]) != ("GET", path)] + ([once] if once else []) + [good]
            for route in (once, good):   # requests are counted by the route's id, which an old route may have had
                stub.used.pop(id(route), None)
        self._offer, self._still_at = None, None
        if interrupt != "none":
            at = half // BLOCK * BLOCK
            self._offer = {"how": interrupt, "version": version, "route": once, "at": at, "block": file.read_bytes()[at:at + BLOCK], "armed": False}
        self.emit({"t": "update", "vt": round(self.run.vt, 3), "state": "offered", "version": version, "path": path, "kb": round(half / 512), "interrupt": interrupt})

    def _update_changes(self):
        """After each slice: starts, the interruption, and the new version's word that it works."""
        if not self.updates:
            return
        r = self.run
        for _, line in r.uart[self._start_n:]:
            if m := STARTS.search(line):
                self._started(int(m[1], 16))
        self._start_n = len(r.uart)
        if self._offer and self._interrupted(self._offer):
            how, self._offer = self._offer["how"], None
            self.emit({"t": "update", "vt": round(r.vt, 3), "state": "interrupted", "how": how})
            if how == "power":
                self.cut_power()
            else:
                self._still_at = r.vt + STAYS_S
        if self._still_at is not None and r.vt >= self._still_at:
            self._still_at = None
            if self._runs:
                self._say_runs("no restart", False)
        run = self._runs
        if run and run["slot"] is not None and not run["kept"]:
            at = next((o for o, _, kind, sub, _ in self._table if (kind, sub) == (1, 0)), None)
            slots = sum(kind == 0 and sub & 0x10 != 0 for _, _, kind, sub, _ in self._table)
            if at is not None and confirmed(r.engine.flash_read(at, 2 * BLOCK), run["slot"], slots):
                run["kept"] = True
                self.emit({"t": "update", "vt": round(r.vt, 3), "state": "kept", "version": run["version"]})

    def _interrupted(self, offer: dict) -> bool:
        if offer["route"]:   # the server's faults: once it answered with that route
            return id(offer["route"]) in self.run.services["http"].used
        there = [self.run.engine.flash_read(o + offer["at"], BLOCK) == offer["block"] for o, _, kind, sub, _ in self._table if kind == 0 and sub & 0x10]
        if not any(there):   # the image's middle may lie there from an earlier download: it has to go first
            offer["armed"] = True
        return offer["armed"] and any(there)

    def _started(self, offset: int):
        entry = next((e for e in self._table if e[0] == offset), None)
        before, sub = self._runs, entry[3] if entry else 0
        version = self._versions.get(image_id(self.run.engine.flash_read(offset, SHA_AT + SHA_LEN)), 0)
        self._runs = {"version": version, "partition": entry[4] if entry else hex(offset), "slot": sub & 0xF if sub & 0x10 else None, "kept": not sub & 0x10}
        self._still_at = None
        if version != 1:
            self._coverage_ends(version)
        if len(self._versions) > 1:   # nothing to say before the first offer
            self._say_runs("start", bool(before) and version < before["version"])

    def _say_runs(self, after: str, back: bool):
        run = self._runs
        self.emit({"t": "update", "vt": round(self.run.vt, 3), "state": "runs", "version": run["version"], "partition": run["partition"], "after": after,
                   "went_back": back, "kept": run["kept"]})
