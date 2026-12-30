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
from pathlib import Path

LIMIT = 6_000_000_000   # bytes of cache; one chip and configuration takes about 180 MB


def options(ex: Path, env: str) -> dict:
    """The options of env in the project's platformio.ini: its own section, then those it extends, then [env]. Empty without the env."""
    ini = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",), inline_comment_prefixes=(";",))
    ini.read(ex / "platformio.ini")
    out, todo = {}, [f"env:{env}", "env"] if ini.has_section(f"env:{env}") else []
    while todo:
        name = todo.pop(0)
        if ini.has_section(name):
            for k, v in ini.items(name):
                out.setdefault(k, v)
            if ini.has_option(name, "extends"):
                todo[:0] = [x.strip() for x in ini.get(name, "extends").split(",")]
    return out


def is_idf(ex: Path, env: str) -> bool:
    return options(ex, env).get("framework", "").strip() == "espidf"


def kind(ex: Path, env: str) -> tuple:
    """What two ESP-IDF builds have in common when the second finds the framework's objects of the first: the board, the configuration and the
    macros given to every file. Only for dealing out work (scripts/parts.py): the cache itself compares the compile commands."""
    o = options(ex, env)
    named = re.search(r"""SDKCONFIG_DEFAULTS=["']?([^"'\s]+)""", o.get("board_build.cmake_extra_args", ""))
    lines = [x for n in (named.group(1).split(";") if named else ["sdkconfig.defaults"]) if (ex / n).exists() for x in (ex / n).read_text().splitlines()]
    macros = sorted(re.findall(r"-D\w+[^\s']*", o.get("build_flags", "")))
    return (o.get("board"), "\n".join(sorted(x for x in lines if x and x[0] != "#")), " ".join(macros), o.get("custom_verino_arduino", ""))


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


def is_object(f: Path) -> bool:
    """A compiled object (a relocatable ELF file) or an archive of them."""
    with f.open("rb") as x:
        head = x.read(18)
    return head[:8] == b"!<arch>\n" or (head[:4] == b"\x7fELF" and head[16:18] == b"\x01\x00")


def trim(cache: Path, limit: int = LIMIT) -> None:
    """Leaves only compiled objects in the cache. PlatformIO keeps generated files too, and gives an old linker script to a build with another
    configuration: its command and the files it names are the same (an ESP32-C6 image then has no app description at its start, or a wrong layout).
    An overfull cache begins again: PlatformIO never empties it."""
    size = 0
    for f in [f for f in cache.glob("??/*") if f.is_file()]:
        if is_object(f):
            size += f.stat().st_size
        else:
            f.unlink()
    if size > limit:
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
    rc = subprocess.run(["pio", "run", "-s", "-e", env], cwd=slot, env={**os.environ, "PLATFORMIO_BUILD_CACHE_DIR": str(cache)}).returncode
    if rc == 0:
        take_back(slot, ex, env)
    return rc


if __name__ == "__main__":   # python3 checks/one_folder.py <project> <env> <home>
    sys.exit(main(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), Path(os.environ["VERINO_DIR"]).resolve()))
