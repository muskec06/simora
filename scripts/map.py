#!/usr/bin/env python3
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Where things are, without reading files.

  python3 scripts/map.py              one line per module: lines, path, first docstring line
  python3 scripts/map.py FILE.py ...  classes and functions with line numbers and their first docstring line
"""
import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def first(node) -> str:
    return (ast.get_docstring(node) or "").split("\n")[0][:100]


def modules() -> None:
    files = subprocess.run(["git", "ls-files", "simora/*.py", "checks/*.py", "scripts/*"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split()
    for f in files:
        text = (ROOT / f).read_text()
        doc = first(ast.parse(text)) if f.endswith(".py") else ""
        print(f"{text.count(chr(10)):5} {f}  {doc}")


def outline(path: str) -> None:
    def walk(body, depth):
        for n in body:
            if isinstance(n, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                kind = "class " if isinstance(n, ast.ClassDef) else ""
                args = "" if kind else f"({', '.join(a.arg for a in n.args.args)})"
                print(f"{n.lineno:5}-{n.end_lineno:<5}{'  ' * depth}{kind}{n.name}{args}  {first(n)}".rstrip())
                if kind:
                    walk(n.body, depth + 1)
    walk(ast.parse(Path(path).read_text()).body, 0)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        outline(p)
    if len(sys.argv) == 1:
        modules()
