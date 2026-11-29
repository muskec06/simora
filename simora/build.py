"""Fast firmware builds for live sessions (S3-03): a pool of fixed build directories.

PlatformIO and ESP-IDF build trees record absolute paths: a copied tree builds again from scratch (measured
90 s for an ESP32-C3 project, S3-03), while the same tree rebuilds a changed app.cpp in 1.4 s (BlackPill)
to 4.4 s (ESP32-C3). So each build runs in one of a few slots that stay at fixed paths; the project's
files are synced into the slot (unchanged files keep their times, so only what changed is compiled) and
the slot's `.pio` is kept. A slot that last built the same project is preferred.

    python -m simora build <project dir> -e <env> [--root DIR] [--slots N]
"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

SKIP = {".pio", ".git", ".simora", "__pycache__", ".vscode"}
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


def sync(project: Path, slot: Path) -> dict:
    """Makes slot hold exactly the project's files (outside .pio); returns counts of written and removed."""
    src = project_files(project)
    have = project_files(slot)
    written = removed = 0
    for rel, p in src.items():
        dst = slot / rel
        data = p.read_bytes()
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


class BuildPool:
    def __init__(self, root: Path | None = None, slots: int = 2):
        self.root, self.slots = (root or default_root()), slots
        self.root.mkdir(parents=True, exist_ok=True)

    def _slot(self, env: str, project_id: str):
        """Locks and returns a free slot directory for env, preferring the one that built project_id last."""
        cands = [self.root / f"{env}-{k}" for k in range(self.slots)]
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

    def build(self, project: Path, env: str, out: Path | None = None, timeout: float = 900) -> dict:
        project = project.resolve()
        project_id = hashlib.sha1(str(project).encode()).hexdigest()[:12]
        slot, fd = self._slot(env, project_id)
        t0 = time.time()
        try:
            synced = sync(project, slot)
            (slot / ".simora-project").write_text(project_id)
            (slot / ".simora-used").write_text(str(time.time()))
            p = subprocess.run(["pio", "run", "-e", env], cwd=slot, capture_output=True, text=True, timeout=timeout)
            log = p.stdout + p.stderr
            build_dir = slot / ".pio" / "build" / env
            result = {"ok": p.returncode == 0, "env": env, "slot": str(slot), "seconds": round(time.time() - t0, 1),
                      "synced": synced, "size": [m.group(0) for m in SIZE.finditer(log)],
                      "compiled": log.count("Compiling "), "log_tail": log.strip().splitlines()[-15:]}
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


def main_build(project: Path, env: str, root: Path | None, slots: int, out: Path | None) -> int:
    r = BuildPool(root, slots).build(project, env, out)
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1
