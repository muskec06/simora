# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""PlatformIO, before the build: the app's own files without the optimiser when the page asks for exact lines (simora/build.py EXACT). A file and not a setting
in platformio.ini, because PlatformIO throws the whole build away when a setting changes."""
from pathlib import Path

Import("env")  # noqa: F821

if Path(env.subst("$PROJECT_DIR"), "include", "simora-exact").is_file():  # noqa: F821
    env.Append(SRC_BUILD_FLAGS=["-O0"])  # noqa: F821
