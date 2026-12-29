# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora setup` and `simora doctor` (phase 32/02): the simulators are programs of their own (T-003); where they are found, how they get there, and what is missing.
A variable that is set wins ($RENODE, $QEMU_XTENSA, $QEMU_RISCV32, $ESP_EMU); else the program is looked for in Simora's cache folder. Nothing is installed outside that folder."""
import hashlib
import os
import platform
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

RENODE = "1.17.0"
ESP_EMU = "1.6.0"
QEMU_PACK = "simora-qemu-9.2.2-20260417-d92d1bf9a519-{machine}"   # scripts/qemu-pack.sh name
RENODE_FROM = {m: (f"https://github.com/renode/renode/releases/download/v{RENODE}/renode-{RENODE}.{name}", sha) for m, name, sha in (
    ("linux-x86_64", "linux-portable.tar.gz", "4ba7c68b59e2447f188ef4b4b112fcccd2802582c460beedceb63b84e5605a5f"),
    ("linux-aarch64", "linux-arm64-portable.tar.gz", "e9051578411441bfb47b77de0381cfba3badce03663367fab561472fd7807f1f"),
    ("macos-arm64", "osx-arm64-portable.dmg", "63b1fb691207f503cea937e4ec8fad3e068a517d0abac3c24c0206c62f6c4d12"))}
ESP_EMU_FROM = {m: (f"https://github.com/espressif/esp-emulator/releases/download/v{ESP_EMU}/esp-emu-{ESP_EMU}-{name}.tar.gz", sha) for m, name, sha in (
    ("linux-x86_64", "x86_64-unknown-linux-gnu", "702c6b3e10eeca2634c4a760cb7f03997a47cbf30c58fc155c95f7b610402dec"), ("linux-aarch64", "aarch64-unknown-linux-gnu", "c13ae18cf8733aa95242a3c232b281b597ab5bc36b80d0fdf0bdf66149217f3f"),
    ("macos-arm64", "aarch64-apple-darwin", "9d5e3af3ce4b54642f6a4a45957fcae6d0e5628513eaeb01bb72ffd9062169dc"))}
# variable: what it runs, where it can be in the cache folder (one built here first), the option of `simora setup` that brings it
ENGINES = {"RENODE": ("STM32, i.MX RT, nRF52840, Nuvoton", ("renode/renode",), ""),
           "QEMU_XTENSA": ("ESP32, ESP32-S3", ("qemu/build/qemu-system-xtensa", "qemu-pack/bin/qemu-system-xtensa"), " --qemu <archive>"),
           "QEMU_RISCV32": ("ESP32-C3", ("qemu/build-riscv/qemu-system-riscv32", "qemu-pack/bin/qemu-system-riscv32"), " --qemu <archive>"),
           "ESP_EMU": ("ESP32-C5, ESP32-C6, Wi-Fi and BLE", ("esp-emu/esp-emu",), " --esp-emu")}


class SetupError(RuntimeError):
    pass


def machine() -> str:
    """linux-x86_64, linux-aarch64, macos-arm64: the key of the tables above."""
    system = {"Darwin": "macos"}.get(platform.system(), platform.system().lower())
    return f"{system}-{platform.machine()}"


def cache() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "simora"


def engine(var: str) -> str | None:
    """The program behind a variable of ENGINES, or None."""
    return os.environ.get(var) or next((str(cache() / p) for p in ENGINES[var][1] if (cache() / p).is_file()), None) or (shutil.which("esp-emu") if var == "ESP_EMU" else None)


def pio_env() -> dict:
    """The environment of a PlatformIO that Simora starts: without its telemetry (on by default: board, platform, a hash of the project's path), unless the
    variable is set. PlatformIO's own setting and the runs that the user starts stay as they are."""
    return {"PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no", **os.environ}


def platformio() -> str | None:
    """The `pio` program: on the path, beside this Python (an environment that was not activated), or where the IDE extension keeps it."""
    beside = [Path(sys.executable).parent / "pio", Path.home() / ".platformio" / "penv" / "bin" / "pio"]
    return shutil.which("pio") or shutil.which("platformio") or next((str(p) for p in beside if p.is_file()), None)


def missing(var: str) -> str:
    """What to tell when a run needs it."""
    return f"the simulator for {ENGINES[var][0]} is not installed: simora setup{ENGINES[var][2]}   (or set {var} to the program; `simora doctor` shows what is there)"


def fetch(source: str, to: Path, sha256: str, say=print) -> Path:
    """The file at an address or on this computer, at `to`; refused when its hash is another."""
    if re.match(r"https?://", source):
        say(f"downloading {source}")
        try:
            with urllib.request.urlopen(source, timeout=60) as r, open(to, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        except OSError as ex:
            raise SetupError(f"{source}: {ex}") from ex
    else:
        if not Path(source).is_file():
            raise SetupError(f"{source}: no such file")
        shutil.copyfile(source, to)
    with open(to, "rb") as f:
        got = hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()
    if got != sha256:
        raise SetupError(f"{source} is not the file it should be (sha256 {got}, expected {sha256}): nothing was installed")
    return to


def unpack(archive: Path, folder: Path) -> None:
    """The archive's one top folder becomes `folder`, at once: a stopped set-up leaves nothing half there."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".setup-") as t:
        with tarfile.open(archive) as tar:
            for m in tar:   # checked here: the `data` filter of older Pythons (3.10.12) refuses Renode's own links
                at = posixpath.join(posixpath.dirname(m.name), m.linkname) if m.issym() else m.linkname if m.islnk() else m.name
                if any(n.startswith("/") or posixpath.normpath(n).split("/")[0] == ".." for n in (m.name, at)) or m.isdev():
                    raise SetupError(f"{archive.name}: unsafe path {m.name}")
            tar.extractall(t, **({"filter": "tar"} if hasattr(tarfile, "tar_filter") else {}))
        tops = list(Path(t).iterdir())
        if len(tops) != 1 or not tops[0].is_dir():
            raise SetupError(f"{archive.name}: not one folder inside")
        if folder.exists():
            shutil.rmtree(folder)
        tops[0].rename(folder)


def unpack_dmg(image: Path, folder: Path) -> None:
    """A Mac's disk image with one app in it: the app's program folder becomes `folder`."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".setup-") as t:
        at = Path(t) / "image"
        at.mkdir()
        try:
            subprocess.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint", str(at), str(image)], check=True)
            try:
                shutil.copytree(next(at.glob("*.app")) / "Contents" / "MacOS", Path(t) / "app", symlinks=True)
            finally:
                subprocess.run(["hdiutil", "detach", "-quiet", "-force", str(at)], check=True)
        except (StopIteration, subprocess.CalledProcessError) as ex:
            raise SetupError(f"{image.name}: could not be unpacked ({ex!r})") from ex
        if folder.exists():
            shutil.rmtree(folder)
        (Path(t) / "app").rename(folder)


def _release(var: str, folder: str, where: dict, machine: str, say) -> None:
    if engine(var):
        return
    if machine not in where:
        raise SetupError(f"{folder}: no release for {machine} that Simora was tried with; set {var} to a program of your own")
    with tempfile.TemporaryDirectory() as t:
        url, sha = where[machine]
        (unpack_dmg if url.endswith(".dmg") else unpack)(fetch(url, Path(t) / url.rsplit("/", 1)[1], sha, say), cache() / folder)


def qemu_pack(source: str, on: str, say=print) -> None:
    """source: the archive of scripts/qemu-pack.sh, or the folder or address that holds it and its .sha256 file."""
    name = QEMU_PACK.format(machine=on)
    base = re.sub(rf"/?({re.escape(name)}\.tar\.gz)?$", "", source) or "."
    with tempfile.TemporaryDirectory() as t:
        listed = Path(t) / "sums"
        try:
            if re.match(r"https?://", base):
                with urllib.request.urlopen(f"{base}/{name}.sha256", timeout=60) as r:
                    listed.write_bytes(r.read(1 << 16))
            else:
                shutil.copyfile(f"{base}/{name}.sha256", listed)
        except OSError as ex:
            raise SetupError(f"{base}: {name}.sha256 is not there ({ex}); this Simora needs {name}.tar.gz") from ex
        sums = dict(reversed(line.split(maxsplit=1)) for line in listed.read_text().splitlines() if line.strip())
        if f"{name}.tar.gz" not in sums:
            raise SetupError(f"{name}.sha256 does not name the archive")
        unpack(fetch(f"{base}/{name}.tar.gz", Path(t) / "q.tar.gz", sums[f"{name}.tar.gz"], say), cache() / "qemu-pack")


def setup(qemu: str | None = None, esp_emu: bool = False, only_esp_emu: bool = False, say=print) -> int:
    """Brings what is not there yet; the exit code."""
    on, bad = machine(), 0
    if platform.system() not in ("Linux", "Darwin"):
        say(f"{platform.system()}: Simora runs in WSL2, not beside it. In a terminal: wsl --install   then everything inside it as on Linux (docs/start.md)")
        return 1
    jobs = [] if only_esp_emu else [("Renode", lambda: _release("RENODE", "renode", RENODE_FROM, on, say))]
    if qemu:
        jobs.append(("QEMU", lambda: qemu_pack(qemu, on, say)))
    if esp_emu or only_esp_emu:
        jobs.append(("esp-emulator", lambda: _release("ESP_EMU", "esp-emu", ESP_EMU_FROM, on, say)))
    for name, job in jobs:
        try:
            job()
        except (SetupError, OSError, tarfile.TarError) as ex:
            bad = 1
            say(f"{name}: {ex}")
    return bad if only_esp_emu else max(bad, doctor(say))


PAGES = ("start", "init", "limits", "models", "stress", "platformio", "network", "modem", "debugging", "live-protocol")   # docs/ for users: in the wheel (scripts/wheel.sh)


def docs(page: str | None, say=print) -> int:
    from . import data
    name = Path(page or "").name.removesuffix(".md")
    if name in PAGES:
        say((data("docs") / f"{name}.md").read_text())
        return 0
    for p in PAGES:
        say(f"simora docs {p:<15} {(data('docs') / f'{p}.md').read_text().splitlines()[0].lstrip('# ')}")
    return 1 if page else 0


def answers(exe: str) -> str:
    """The first line that tells its version, or "" when it does not start; SetupError says why."""
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as ex:
        raise SetupError(str(ex)) from ex
    said = (r.stdout + r.stderr).strip()
    if r.returncode:
        raise SetupError((said.splitlines() or [f"exit code {r.returncode}"])[-1])
    return next((line.strip() for line in said.splitlines() if re.search(r"\d+\.\d+", line)), "")


def doctor(say=print) -> int:
    """What is there, what is missing and the command that mends it. 1 when Renode or QEMU is missing or does not start."""
    from . import __version__
    bad = 0
    say(f"ok       simora {__version__}, Python {platform.python_version()} at {sys.executable}")
    for var, (chips, _, how) in ENGINES.items():
        exe, needed = engine(var), var != "ESP_EMU"
        if not exe:
            bad |= needed
            say(f"{'missing' if needed else 'no'}{' ' * (2 if needed else 7)}{var}: {chips}. Get it: simora setup{how}")
            continue
        try:
            say(f"ok       {var}: {chips}. {answers(exe)[:90]}")
        except SetupError as ex:
            bad = 1
            say(f"broken   {var}: {exe} does not start: {ex}")
    pio = platformio()
    say(f"ok       PlatformIO at {pio}" if pio else "no       PlatformIO: only for projects that it builds. Get it: pip install platformio")
    return int(bad)
