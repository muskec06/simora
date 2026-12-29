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

A build with a base is also kept under what went into it (`firmware/` next to the slots): the same sources with the
same libraries and tools come back without a compiler, for any session. `python -m simora warm` fills that store with
the projects a new user starts from.
"""
import contextlib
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

from .install import pio_env, platformio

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
        if base is not None and rel.startswith(("sdkconfig.", "platformio.ini")):   # ESP-IDF reads the defaults only when it has no sdkconfig yet
            for old in slot.glob("sdkconfig.*"):
                if old.name not in src:
                    old.unlink()
    for rel in set(have) - set(src):
        (slot / rel).unlink()
        removed += 1
    return {"written": written, "removed": removed}



ERROR_RX = re.compile(r"(error:|fatal error:|undefined reference to|multiple definition of)")


# The build folder of an object was not there yet when its compiler started: seen now and then on a busy machine (cause unknown), and a second
# run always passed. No fault of the user's code, so no error of theirs.
LOST_FOLDER = re.compile(r"(?:can't create|error: opening dependency file) \S+: No such file or directory")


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
                         env=dict(pio_env(), PYTHONUNBUFFERED="1"),   # else the lines arrive in blocks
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


FIRMWARE = ("firmware.elf", "firmware.bin", "bootloader.bin", "partitions.bin", "ota_data_initial.bin")   # what an engine needs
EXACT = "include/simora-exact"   # a project with this file gets -O0 for its own files: the lines that ran are exact (buildbase/src_flags.py)
LIB_SKIP = SKIP | {"docs", "tests", "test", "examples", "node_modules", ".github"}


def library_key(base: Path) -> str:
    """What every build on this base shares: its files, the Verino clones (by name, size and time: 2000 files) and
    PlatformIO's packages. A slot built with another key compiles again, and a kept firmware is out of date."""
    h = hashlib.sha256()
    for rel, p in sorted(project_files(base).items()):
        h.update(rel.encode() + p.read_bytes())
    for var in ("VERINO_DIR", "VERINO_DRIVERS_DIR"):
        for d, names, files in os.walk(os.environ.get(var) or os.devnull):
            names[:] = sorted(n for n in names if n not in LIB_SKIP)
            for f in sorted(files):
                s = os.stat(os.path.join(d, f), follow_symlinks=False)
                h.update(f"{d}/{f} {s.st_size} {s.st_mtime_ns}\n".encode())
    pio = Path(os.environ.get("PLATFORMIO_CORE_DIR", Path.home() / ".platformio"))
    for d in sorted([*pio.glob("packages/*/package.json"), *pio.glob("platforms/*/platform.json")]):
        h.update(f"{d} {d.stat().st_mtime_ns}\n".encode())
    return h.hexdigest()[:16]


def copy_objects(src: Path, out: Path) -> None:
    """The app's own object files, which say whose functions are whose (simora/coverage.py)."""
    shutil.rmtree(out / "src", ignore_errors=True)
    for o in (src / "src").rglob("*.o"):
        dst = out / "src" / o.relative_to(src / "src")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(o, dst)


class BuildPool:
    KEEP_BYTES = 1_000_000_000   # kept firmware; the least recently used goes first

    def __init__(self, root: Path | None = None, slots: int = 2):
        self.root, self.slots = (root or default_root()), slots
        self.root.mkdir(parents=True, exist_ok=True)

    def _kept(self, project: Path, env: str, base: Path, libs: str) -> Path:
        """Where the firmware of exactly these sources is kept."""
        h = hashlib.sha256(f"{env} {libs}\n".encode())
        for rel, p in sorted(overlay(project, base).items()):
            data = p.read_bytes()
            h.update(f"{rel} {len(data)}\n".encode() + data)
        return self.root / "firmware" / f"{env}-{h.hexdigest()[:24]}"

    @staticmethod
    def _take(kept: Path, out: Path, t0: float) -> dict | None:
        """The kept firmware copied to out, as a build result; None when there is none."""
        try:
            result = json.loads((kept / "result.json").read_text())
            out.mkdir(parents=True, exist_ok=True)
            for p in kept.iterdir():
                if p.name in FIRMWARE:
                    shutil.copy2(p, out / p.name)
            copy_objects(kept, out)
            os.utime(kept)
        except (OSError, ValueError):   # not kept, or removed by another build just now
            return None
        return dict(result, cached=True, compiled=0, seconds=round(time.time() - t0, 1), firmware=str(out / "firmware.elf"))

    def _keep(self, kept: Path, out: Path, result: dict) -> None:
        """Keeps the firmware for the next build of the same source. Other sessions and servers use the same folder, so any part of it may
        go away meanwhile; the build itself is done, so nothing here may fail it."""
        tmp = kept.with_name(f"{kept.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            tmp.mkdir(parents=True)
            for name in FIRMWARE:
                if (out / name).exists():
                    shutil.copy2(out / name, tmp / name)
            copy_objects(out, tmp)
            (tmp / "result.json").write_text(json.dumps(result))
            shutil.rmtree(kept, ignore_errors=True)
            tmp.rename(kept)
        except OSError:   # another build kept the same firmware first, or the disk is full
            shutil.rmtree(tmp, ignore_errors=True)
        have = []
        for d in kept.parent.iterdir():
            try:
                if d.is_dir() and d.suffix != ".tmp":
                    have.append((d.stat().st_mtime, sum(p.stat().st_size for p in d.rglob("*")), d))
            except OSError:   # removed by another build just now
                continue
        total = 0
        for _, size, d in sorted(have, reverse=True):
            total += size
            if total > self.KEEP_BYTES and d != kept:
                shutil.rmtree(d, ignore_errors=True)

    def prewarm(self, project: Path, env: str, base: Path | None = None) -> list:
        """Builds project into every slot of env that has no build yet (at server start): a user's first build
        then only compiles what differs from it (S3-03). Returns the results, one per slot built."""
        out = []
        for k in range(self.slots):
            d = self.root / f"{env}-{k}"
            if not (d / ".pio" / "build" / env / "firmware.elf").exists():
                out.append(self.build(project, env, slot_index=k, base=base))
        return out

    def _slot(self, env: str, project_id: str, only: int | None = None, libs: str = "", waiting=None):
        """Locks and returns a free slot directory for env: one with today's libraries before one that would compile
        them all again, and among those the one that built project_id last. While another build fills the first slot, a
        second one would compile the same framework at half the speed: wait for it, `waiting()` is called once."""
        cands = [self.root / f"{env}-{k}" for k in (range(self.slots) if only is None else [only])]
        for d in cands:
            d.mkdir(parents=True, exist_ok=True)

        def note(d, name):
            return (d / name).read_text() if (d / name).exists() else None
        # then a slot already built for env (the framework's objects are shared), then the least recently used
        cands.sort(key=lambda d: (note(d, ".simora-libs") != libs, note(d, ".simora-project") != project_id,
                                  not (d / ".pio" / "build" / env).exists(),
                                  (d / ".simora-used").stat().st_mtime if (d / ".simora-used").exists() else 0))
        t0, deadline = time.time(), time.time() + 600

        def cold(d):
            return not (d / ".pio" / "build" / env / "firmware.elf").exists()
        while True:
            taken, free = [], []   # slots that other builds have locked, and the rest (locked here now)
            for d in cands:
                fd = os.open(d / ".simora-lock", os.O_CREAT | os.O_RDWR)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    os.close(fd)
                    taken.append(d)
                else:
                    free.append((d, fd))
            free.sort(key=lambda f: cold(f[0]))
            wait = free and taken and cold(free[0][0]) and time.time() - t0 < (300 if all(map(cold, taken)) else 15)
            for _, fd in free[0 if wait else 1:]:
                os.close(fd)   # and the lock with it
            if free and not wait:
                return free[0]
            if wait and waiting:
                waiting()
                waiting = None
            if time.time() > deadline:
                raise TimeoutError(f"no free build slot for {env}")
            time.sleep(0.5)

    def build(self, project: Path, env: str, out: Path | None = None, timeout: float = 900,
              slot_index: int | None = None, base: Path | None = None, progress=None) -> dict:
        project = project.resolve()
        project_id = hashlib.sha1(str(project).encode()).hexdigest()[:12]
        libs, t0 = library_key(base) if base is not None else "", time.time()
        if base is None or out is None or slot_index is not None:
            return self._build(project, project_id, env, out, timeout, slot_index, base, progress, libs)
        kept = self._kept(project, env, base, libs)
        kept.parent.mkdir(exist_ok=True)
        with open(kept.parent / f"{env}.lock-{kept.name[-4:]}", "w") as lock:   # the same project at the same time: built once (another waits by chance, 1 in 65536)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if progress:
                    progress("wait", 0, True)
                fcntl.flock(lock, fcntl.LOCK_EX)
            if (result := self._take(kept, out, t0)) is None:
                result = self._build(project, project_id, env, out, timeout, slot_index, base, progress, libs)
                if result["ok"] and self._kept(project, env, base, library_key(base)) == kept:   # not changed under the build
                    self._keep(kept, out, result)
            return result

    @contextlib.contextmanager
    def _installs_alone(self, env: str, first: bool):
        """The first build of an env installs PlatformIO's platform and toolchain, and two at a time break each other's packages: until one
        build of env has succeeded here, only one such build runs."""
        mark = self.root / f".built-{env}"
        if not first or mark.exists():
            yield
            return
        with open(self.root / "install.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            if mark.exists():   # another build has installed it meanwhile
                fcntl.flock(f, fcntl.LOCK_UN)
            yield

    def _build(self, project: Path, project_id: str, env: str, out, timeout, slot_index, base, progress, libs: str) -> dict:
        slot, fd = self._slot(env, project_id, slot_index, libs, progress and (lambda: progress("wait", 0, True)))
        t0 = time.time()
        try:
            synced = sync(project, slot, base)
            (slot / ".simora-project").write_text(project_id)
            (slot / ".simora-used").write_text(str(time.time()))
            where, mark = f"{os.environ.get('VERINO_DIR')} {os.environ.get('VERINO_DRIVERS_DIR')}", slot / ".simora-where"
            if not mark.exists() or mark.read_text() != where:   # links to another clone: PlatformIO stumbles over them ("Removing unused dependencies")
                shutil.rmtree(slot / ".pio" / "libdeps", ignore_errors=True)
                mark.write_text(where)
            build_dir = slot / ".pio" / "build" / env
            first = not (build_dir / "firmware.elf").exists()   # the framework too: minutes instead of seconds
            with self._installs_alone(env, first):
                for _ in range(2):
                    code, log = run_logged([platformio() or "pio", "run", "-e", env], slot, timeout,
                                           progress and (lambda step, n: progress(step, n, first)))
                    if code == 0 or not LOST_FOLDER.search(log):
                        break
            (slot / ".simora-log").write_text(log)   # the whole of it, for a failure that names no compiler error
            result = {"ok": code == 0, "env": env, "slot": str(slot), "seconds": round(time.time() - t0, 1),
                      "synced": synced, "size": [m.group(0) for m in SIZE.finditer(log)],
                      "compiled": log.count("Compiling "), "log_tail": log.strip().splitlines()[-15:],
                      "errors": compiler_errors(log)}
            if result["ok"]:
                (slot / ".simora-libs").write_text(libs)
                (self.root / f".built-{env}").touch()
            if result["ok"] and out is not None:   # the files an engine needs: ELF, and for ESP32 the images
                out.mkdir(parents=True, exist_ok=True)
                for name in FIRMWARE:
                    if (build_dir / name).exists():
                        shutil.copy2(build_dir / name, out / name)
                copy_objects(build_dir, out)
                result["firmware"] = str(out / "firmware.elf")
            elif result["ok"]:
                result["firmware"] = str(build_dir / "firmware.elf")
            return result
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def warm(boards: list, examples: bool = False, pool: BuildPool | None = None, say=print) -> int:
    """Builds the starter project (and the examples) of these boards, as the page sends them, so that a new user's
    first Build & run needs no compiler. Returns the number that failed."""
    import tempfile
    from .appboards import BOARDS, DEFAULT_PARTS, EXAMPLES, EXAMPLE_LIST, TEMPLATES
    from .appparts import resolve_parts
    from .appsession import write_project
    from .bench import prepare
    pool, failed = pool or BuildPool(), 0
    for board in boards:
        jobs = [("starter", {"src/app.cpp": (TEMPLATES / f"{BOARDS[board].get('template', board)}.cpp").read_text()}, DEFAULT_PARTS)]
        for e in EXAMPLE_LIST if examples else ():
            if board in e["boards"]:
                jobs.append((e["id"], {"src/app.cpp": (EXAMPLES / e["file"]).read_text(),
                                       **{k: (EXAMPLES / v).read_text() for k, v in e.get("web", {}).items()}}, e["parts"]))
        for name, files, parts in jobs:
            with tempfile.TemporaryDirectory(prefix="simora-warm-") as tmp:
                try:
                    p = prepare(board, files, resolve_parts(board, parts))
                    write_project(p["files"], Path(tmp) / "project")
                    r = pool.build(Path(tmp) / "project", p["env"], Path(tmp) / "firmware", base=BASE)
                except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as ex:
                    r = {"ok": False, "seconds": 0, "errors": [str(ex)]}
            failed += not r["ok"]
            say(f"{'ok  ' if r['ok'] else 'FAIL'} {board} {name}: "
                + (("kept already" if r.get("cached") else f"{r['seconds']} s") if r["ok"] else str((r.get("errors") or r.get("log_tail"))[:2])))
    return failed


def main_build(project: Path, env: str, root: Path | None, slots: int, out: Path | None, prewarm: bool = False,
               base: Path | None = None) -> int:
    if prewarm:
        rs = BuildPool(root, slots).prewarm(project, env, base)
        print(json.dumps([{k: r[k] for k in ("ok", "slot", "seconds", "compiled")} for r in rs], indent=1))
        return 0 if all(r["ok"] for r in rs) else 1
    r = BuildPool(root, slots).build(project, env, out, base=base)
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1
