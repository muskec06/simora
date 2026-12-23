# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Fast firmware builds for live sessions (S3-03): a pool of fixed build directories.

PlatformIO and ESP-IDF build trees record absolute paths: a copied tree builds again from scratch (measured
90 s for an ESP32-C3 project, S3-03), while the same tree rebuilds a changed app.cpp in 1.4 s (BlackPill)
to 4.4 s (ESP32-C3). So each build runs in one of a few slots that stay at fixed paths; the project's
files are synced into the slot (unchanged files keep their times, so only what changed is compiled) and
the slot's `.pio` is kept. A slot that last built the same project is preferred.

    python -m simora build <project dir> -e <env> [--base] [--root DIR] [--slots N]

With --base the slot is Simora's build base (simora/buildbase: every Verino driver, fixed ESP-IDF files) and
the project gives only src/ and include/: any project of a board then compiles only its own sources.
"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

SKIP = {".pio", ".git", ".simora", "__pycache__", ".vscode", "managed_components"}   # ESP-IDF fetches the last once
SIZE = re.compile(r"^(RAM|Flash):.*$", re.M)


def default_root() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "simora" / "builds"


def project_files(project: Path) -> dict:
    """Relative path -> absolute path of the files a build needs (everything but build output and VCS)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(project):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for f in filenames:
            if f.startswith(".simora-"):   # the slot's own bookkeeping
                continue
            p = Path(dirpath) / f
            out[p.relative_to(project).as_posix()] = p
    return out


BASE = Path(__file__).parent / "buildbase"   # the fixed project of live-session builds (platformio.ini there)
USER_DIRS = ("src/", "include/")


def overlay(project: Path, base: Path | None) -> dict:
    """The files a slot should hold: the project's own, or with a base, the base's files with the project's
    src/ and include/ in place of the base's (the base keeps its src/CMakeLists.txt and src/idf_component.yml)."""
    if base is None:
        return project_files(project)
    keep = ("src/CMakeLists.txt", "src/idf_component.yml")   # the base's ESP-IDF component files
    files = {r: p for r, p in project_files(base).items() if not r.startswith(USER_DIRS) or r in keep}
    files.update({r: p for r, p in project_files(project).items() if r.startswith(USER_DIRS) and r not in keep})
    return files


def present_drivers(ini: str) -> str:
    """The base's platformio.ini without the drivers this verino-drivers clone does not have: one missing directory
    would fail every build, not only the apps that use that driver."""
    root = os.environ.get("VERINO_DRIVERS_DIR")
    if not root:
        return ini
    rx = re.compile(r"^\s*symlink://\$\{sysenv\.VERINO_DRIVERS_DIR\}/(\S+)\s*$")
    return "".join(line for line in ini.splitlines(keepends=True)
                   if not (m := rx.match(line)) or (Path(root) / m.group(1)).is_dir())


def sync(project: Path, slot: Path, base: Path | None = None) -> dict:
    """Makes slot hold exactly those files (outside .pio; the build's own sdkconfig.<env> stays); returns
    counts of written and removed."""
    src = overlay(project, base)
    have = {r: p for r, p in project_files(slot).items()
            if not (base is not None and (r.startswith("sdkconfig.") or r == "dependencies.lock"))}
    written = removed = 0
    for rel, p in src.items():
        dst = slot / rel
        data = p.read_bytes()
        if base is not None and rel == "platformio.ini":
            data = present_drivers(data.decode()).encode()
        if dst.exists() and dst.read_bytes() == data:
            continue   # same content: keep its time, the build does not see a change
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        shutil.copymode(p, dst)
        written += 1
    for rel in set(have) - set(src):
        (slot / rel).unlink()
        removed += 1
    return {"written": written, "removed": removed}



ERROR_RX = re.compile(r"(error:|fatal error:|undefined reference to|multiple definition of)")


def compiler_errors(log: str, limit: int = 12) -> list:
    """The compiler's and linker's error lines with the line after each (the source line or a note), first
    ones first. The log's tail is mostly PlatformIO's summary and linker warnings: in 16 of 52 failed builds
    of the eval rounds the tail held no error line at all, so the assistant could not see what failed."""
    lines, out, seen = log.splitlines(), [], set()
    for i, line in enumerate(lines):
        if ERROR_RX.search(line) and line.strip() not in seen:
            seen.add(line.strip())
            out.append(line.strip())
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if nxt and not ERROR_RX.search(nxt) and not nxt.startswith(("Compiling", "*", "=")):
                out.append("    " + nxt)
            if len(seen) >= limit:
                break
    return out


def run_logged(cmd: list, cwd: Path, timeout: float, progress=None) -> tuple:
    """Runs cmd; returns (exit code, stdout + stderr). progress(step, files compiled) is called while it runs, at
    most twice a second and at every new step: "prepare" (configuration), "compile", "link"."""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                         env=dict(os.environ, PYTHONUNBUFFERED="1"),   # else the lines arrive in blocks
                         start_new_session=True)   # its compilers end with it: they hold the pipes open

    late = threading.Event()   # set by the timer, not worked out from the clock: the two start at different instants

    def end():
        late.set()
        kill()

    def kill():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    err = []
    side = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
    side.start()
    timer = threading.Timer(timeout, end)
    timer.start()
    out, n, step, told = [], 0, "prepare", 0.0
    try:
        if progress:
            progress(step, 0)
        for line in p.stdout:
            out.append(line)
            n += "Compiling " in line
            now = "compile" if "Compiling " in line else "link" if line.startswith("Linking ") else step
            if progress and (now != step or (now == "compile" and time.monotonic() - told > 0.5)):
                told = time.monotonic()
                progress(now, n)
            step = now
        p.wait()
        side.join(10)
    finally:
        timer.cancel()
        if p.poll() is None:
            kill()
    if p.returncode < 0 and late.is_set():
        raise subprocess.TimeoutExpired(cmd, timeout)
    return p.returncode, "".join(out) + "".join(err)


class BuildPool:
    def __init__(self, root: Path | None = None, slots: int = 2):
        self.root, self.slots = (root or default_root()), slots
        self.root.mkdir(parents=True, exist_ok=True)

    def prewarm(self, project: Path, env: str, base: Path | None = None) -> list:
        """Builds project into every slot of env that has no build yet (at server start): a user's first build
        then only compiles what differs from it (S3-03). Returns the results, one per slot built."""
        out = []
        for k in range(self.slots):
            d = self.root / f"{env}-{k}"
            if not (d / ".pio" / "build" / env / "firmware.elf").exists():
                out.append(self.build(project, env, slot_index=k, base=base))
        return out

    def _slot(self, env: str, project_id: str, only: int | None = None):
        """Locks and returns a free slot directory for env, preferring the one that built project_id last."""
        cands = [self.root / f"{env}-{k}" for k in (range(self.slots) if only is None else [only])]
        for d in cands:
            d.mkdir(parents=True, exist_ok=True)
        # the slot that built this project, then any slot already built for env (framework and Verino
        # objects are shared by every project of a board), then the least recently used
        cands.sort(key=lambda d: (0 if (d / ".simora-project").exists() and
                                  (d / ".simora-project").read_text() == project_id
                                  else 1 if (d / ".pio" / "build" / env).exists() else 2,
                                  (d / ".simora-used").stat().st_mtime if (d / ".simora-used").exists() else 0))
        deadline = time.time() + 600
        while True:
            for d in cands:
                fd = os.open(d / ".simora-lock", os.O_CREAT | os.O_RDWR)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return d, fd
                except BlockingIOError:
                    os.close(fd)
            if time.time() > deadline:
                raise TimeoutError(f"no free build slot for {env}")
            time.sleep(0.5)

    def build(self, project: Path, env: str, out: Path | None = None, timeout: float = 900,
              slot_index: int | None = None, base: Path | None = None, progress=None) -> dict:
        project = project.resolve()
        project_id = hashlib.sha1(str(project).encode()).hexdigest()[:12]
        slot, fd = self._slot(env, project_id, slot_index)
        t0 = time.time()
        try:
            synced = sync(project, slot, base)
            (slot / ".simora-project").write_text(project_id)
            (slot / ".simora-used").write_text(str(time.time()))
            build_dir = slot / ".pio" / "build" / env
            first = not (build_dir / "firmware.elf").exists()   # the framework too: minutes instead of seconds
            code, log = run_logged(["pio", "run", "-e", env], slot, timeout,
                                   progress and (lambda step, n: progress(step, n, first)))
            result = {"ok": code == 0, "env": env, "slot": str(slot), "seconds": round(time.time() - t0, 1),
                      "synced": synced, "size": [m.group(0) for m in SIZE.finditer(log)],
                      "compiled": log.count("Compiling "), "log_tail": log.strip().splitlines()[-15:],
                      "errors": compiler_errors(log)}
            if result["ok"] and out is not None:   # the files an engine needs: ELF, and for ESP32 the images
                out.mkdir(parents=True, exist_ok=True)
                for name in ("firmware.elf", "firmware.bin", "bootloader.bin", "partitions.bin", "ota_data_initial.bin"):
                    if (build_dir / name).exists():
                        shutil.copy2(build_dir / name, out / name)
                result["firmware"] = str(out / "firmware.elf")
            elif result["ok"]:
                result["firmware"] = str(build_dir / "firmware.elf")
            return result
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def main_build(project: Path, env: str, root: Path | None, slots: int, out: Path | None, prewarm: bool = False,
               base: Path | None = None) -> int:
    if prewarm:
        rs = BuildPool(root, slots).prewarm(project, env, base)
        print(json.dumps([{k: r[k] for k in ("ok", "slot", "seconds", "compiled")} for r in rs], indent=1))
        return 0 if all(r["ok"] for r in rs) else 1
    r = BuildPool(root, slots).build(project, env, out, base=base)
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1
