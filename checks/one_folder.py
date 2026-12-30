# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""ESP-IDF builds of Verino's examples and Simora's spikes in one folder, with one cache of objects (phase 38/01).

Almost all of such a build is the framework. PlatformIO's build cache finds an object again only when the compile command is the same, and the
command holds the project's path: so every project is built at the same path, <home>/examples/slot. A symlink://../.. leads to Verino from there
as it does from Verino's own examples. The cache goes by the content of the sources and the command, never by a name.
"""
import configparser
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LIMIT = 6_000_000_000   # bytes of cache; one chip and configuration takes about 180 MB


def is_idf(ex: Path, env: str) -> bool:
    """Whether env of the project's platformio.ini is an ESP-IDF build: its own section, then those it extends, then [env]."""
    ini = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",), inline_comment_prefixes=(";",))
    ini.read(ex / "platformio.ini")
    todo = [f"env:{env}", "env"] if ini.has_section(f"env:{env}") else []
    while todo:
        name = todo.pop(0)
        if ini.has_option(name, "framework"):
            return ini.get(name, "framework").strip() == "espidf"
        if ini.has_option(name, "extends"):
            todo[:0] = [x.strip() for x in ini.get(name, "extends").split(",")]
    return False


def sources(ex: Path) -> list:
    """The project's files without build output: what git holds or would take."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ex, capture_output=True, check=True).stdout
    return sorted({f for f in out.decode().split("\0") if f and (ex / f).is_file()})


def place(ex: Path, home: Path, verino: Path) -> Path:
    """Puts ex into the one folder, in place of whatever was there, and returns it. sdkconfig.<env> goes too: ESP-IDF would keep the last example's."""
    slot = home / "examples" / "slot"
    shutil.rmtree(slot, ignore_errors=True)
    slot.mkdir(parents=True)
    for old in home.iterdir():
        if old.is_symlink():
            old.unlink()
    for x in verino.iterdir():
        if x.name not in ("examples", ".git", ".pio"):
            (home / x.name).symlink_to(x)
    for f in sources(ex):
        (slot / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ex / f, slot / f)
    return slot


def trim(cache: Path, limit: int = LIMIT) -> None:
    """An overfull cache begins again: PlatformIO never empties it."""
    if sum(f.stat().st_size for f in cache.rglob("*") if f.is_file()) > limit:
        shutil.rmtree(cache)


def take_back(slot: Path, ex: Path, env: str) -> None:
    """The images, the ELF and the app's own objects (coverage) go where the scenarios look for them."""
    src, dst = slot / ".pio" / "build" / env, ex / ".pio" / "build" / env
    shutil.rmtree(dst, ignore_errors=True)
    for f in [*src.glob("*.bin"), src / "firmware.elf", *(src / "src").rglob("*.o")]:
        to = dst / f.relative_to(src)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)


def main(ex: Path, env: str, home: Path, verino: Path) -> int:
    slot, cache = place(ex, home, verino), home / "cache"
    trim(cache)
    shutil.rmtree(ex / ".pio" / "build" / env, ignore_errors=True)   # a build that fails must not leave an older image
    done = subprocess.run(["pio", "run", "-v", "-e", env], cwd=slot, env={**os.environ, "PLATFORMIO_BUILD_CACHE_DIR": str(cache)}, stdout=subprocess.PIPE, text=True)
    rc, log = done.returncode, done.stdout or ""
    import hashlib
    h = lambda s: hashlib.md5(s if isinstance(s, bytes) else s.encode()).hexdigest()[:6]
    cmd = next((x for x in log.splitlines() if re.match(r"\S+gcc .*freertos/\S*tasks\.c\.o", x)), "")
    sd = slot / f"sdkconfig.{env}"
    hdr = next(iter((slot / ".pio/build" / env).rglob("sdkconfig.h")), None)
    pk = Path.home() / ".platformio/packages"
    with open(home / "diag", "a") as f:
        print("diag", time.strftime("%H:%M:%S"), ex.name, env, "kept", log.count("Retrieved "), "gcc", len(re.findall(r"^\S+(?:gcc|g\+\+) ", log, re.M)), "cmd", h(cmd), len(cmd),
              "sdk", h(sd.read_bytes()) if sd.exists() else "-", "hdr", h(hdr.read_bytes()) if hdr else "-", "tools", " ".join(sorted(p.name for p in pk.iterdir() if "tool" in p.name)), "defs", h(" ".join(sorted(re.findall(r"-D\S+", cmd)))), file=f)
    if rc and "spikes" in ex.parts:
        with open(home / "diag", "a") as f:
            print(*("diag! " + x[:300] for x in log.splitlines()[-25:]), sep="\n", file=f)
    if rc == 0:
        take_back(slot, ex, env)
    return rc


if __name__ == "__main__":   # python3 checks/one_folder.py <project> <env> <home>
    sys.exit(main(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), Path(os.environ["VERINO_DIR"]).resolve()))
