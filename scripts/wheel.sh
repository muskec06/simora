#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# The wheel (phase 32/02): what a run and the page need, from the files that git knows. Not in it: Simora's QEMU patches (GPL), tests, spikes, documents, Verino.
#   scripts/wheel.sh OUT
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mkdir -p "$1" && realpath "$1")
stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
git ls-files simora models schemas | grep -Ev '^simora/engines/(qemu-patches/|qemu-build\.sh)|^simora/(subeval\.py|evals/)' | tar -cf - -T - | tar -xf - -C "$stage"
mv "$stage/models" "$stage/schemas" "$stage/simora/"
cp LICENSE NOTICE.md "$stage/"
mkdir "$stage/simora/docs"
for page in $(python3 -c 'from simora.install import PAGES; print(*PAGES)'); do cp "docs/$page.md" "$stage/simora/docs/"; done
python3 - "$stage" <<'E2'
import json
import sys
from pathlib import Path
from simora import __version__
from simora.proof import evidence
stage = Path(sys.argv[1])
(stage / "simora" / "proof.json").write_text(json.dumps({k: {n: sorted(v[n]) for n in ("engines", "by")} for k, v in evidence().items()}))
(stage / "pyproject.toml").write_text(f'''[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"
[project]
name = "simora"
version = "{__version__}"
description = "Runs unchanged firmware on simulated boards"
requires-python = ">=3.10"
license = "LicenseRef-Proprietary"
license-files = ["LICENSE", "NOTICE.md"]
classifiers = ["Private :: Do Not Upload"]
dependencies = ["pyyaml", "jsonschema", "websockets"]
[project.scripts]
simora = "simora.__main__:main"
[tool.setuptools]
include-package-data = false
[tool.setuptools.packages.find]
include = ["simora*"]
[tool.setuptools.package-data]
"*" = ["*", "**/*"]
''')
E2
python3 -m pip wheel -q --no-deps --disable-pip-version-check -w "$out" "$stage"
ls -l "$out"/simora-*.whl
