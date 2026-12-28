# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Nuvoton's StdDriver and start-up code. The package (github.com/OpenNuvoton/m031bsp, Apache-2.0) is fetched once by commit into PlatformIO's folder; nothing of it is
in Simora. $M031BSP names a copy of your own."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from SCons.Script import DefaultEnvironment

COMMIT = "ccc1db4451934a53a210043de1461e5fdaae91af"
env = DefaultEnvironment()


def package() -> Path:
    if own := os.environ.get("M031BSP"):
        return Path(own)
    at = Path(env.subst("$PROJECT_CORE_DIR")) / "numicro" / f"m031bsp-{COMMIT[:12]}"
    if at.exists():
        return at
    print("Fetching Nuvoton's M031BSP (once) ...")
    part = at.with_name(f"{at.name}.{os.getpid()}")
    part.parent.mkdir(parents=True, exist_ok=True)
    try:
        for cmd in (["clone", "-q", "--filter=blob:none", "--no-checkout", "https://github.com/OpenNuvoton/m031bsp", str(part)],
                    ["-C", str(part), "sparse-checkout", "set", "Library/Device", "Library/StdDriver"], ["-C", str(part), "checkout", "-q", COMMIT]):
            subprocess.run(["git", *cmd], check=True)
        part.rename(at)
    except (OSError, subprocess.CalledProcessError) as ex:
        if not at.exists():   # another build may have been first
            sys.stderr.write(f"Error: Nuvoton's package could not be fetched ({ex}). git and the network are needed once, or $M031BSP with a copy of it\n")
            env.Exit(1)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    return at


bsp = package()
device, board = bsp / "Library/Device/Nuvoton/M031", env.BoardConfig()
env.Append(CPPPATH=[str(device / "Include"), str(bsp / "Library/StdDriver/inc"), str(Path(env.PioPlatform().get_package_dir("framework-cmsis")) / "CMSIS/Core/Include")])
if not board.get("build.ldscript", ""):   # Nuvoton's script with this chip's memory
    script = Path(env.subst("$BUILD_DIR")) / "memory.ld"
    text = (device / "Source/GCC/gcc_arm_128k.ld").read_text()
    for region, key in (("FLASH", "upload.maximum_size"), ("RAM", "upload.maximum_ram_size")):
        text = re.sub(rf"(?m)^(\s*{region}\s*\(\w+\)\s*:\s*ORIGIN = \w+, LENGTH = )\w+", rf"\g<1>{int(board.get(key)):#x}", text)
    script.parent.mkdir(parents=True, exist_ok=True)
    if not script.exists() or script.read_text() != text:
        script.write_text(text)
    env.Replace(LDSCRIPT_PATH=str(script))
quiet = env.Clone()
quiet.Append(CCFLAGS=["-w"])
quiet.BuildSources("$BUILD_DIR/device", str(device / "Source"), "+<*.c> +<GCC/*.S> +<GCC/_syscalls.c>")
quiet.BuildSources("$BUILD_DIR/StdDriver", str(bsp / "Library/StdDriver/src"))   # as sources, not a library: retarget.c overrides a weak _write
