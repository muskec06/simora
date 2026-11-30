#!/usr/bin/env python3
"""Stage reports: an append-only log of what each work stage delivered, for the maintainer (S3 onwards).

  python tools/report.py add "<title>" --plan "S3-04b step 5" --note "<1-3 sentences>" --checks "<results>"
  python tools/report.py add ... --since 2026-11-30T05:12 --until 2026-11-30T07:10   # backfill a window
  python tools/report.py last          # the newest entry only (when the maintainer asks)

The tool collects the commits of simora, verino and verino-drivers since the previous entry itself, so an
entry costs one short command. Reports are never read at session start (STATUS.md is the summary); they are
written, not loaded. One file per month: docs/reports/YYYY-MM.md, newest entry last.
Repositories are found next to this one (../verino, ../verino-drivers) or through VERINO_DIR / VERINO_DRIVERS_DIR.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs" / "reports"
STATE = DIR / ".last.json"   # time of the previous entry


def repos() -> dict:
    up = ROOT.parent
    return {"simora": ROOT, "verino": Path(os.environ.get("VERINO_DIR") or up / "verino"),
            "verino-drivers": Path(os.environ.get("VERINO_DRIVERS_DIR") or up / "verino-drivers")}


def commits(repo: Path, since: str | None, until: str | None) -> list[str]:
    if not (repo / ".git").exists():
        return []
    cmd = ["git", "-C", str(repo), "log", "--reverse", "--format=%h %s"]
    cmd += [f"--since={since}"] if since else ["-1"]
    cmd += [f"--until={until}"] if until else []
    out = subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()
    return [l for l in out if not l.split(" ", 1)[1].startswith("docs(report)")]


def add(a) -> int:
    DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now().astimezone()
    since = a.since or (json.loads(STATE.read_text())["at"] if STATE.exists() else None)
    when = datetime.fromisoformat(a.until).astimezone() if a.until else now
    lines = [f"## {when:%Y-%m-%d %H:%M} · {a.title}", ""]
    if a.plan:
        lines.append(f"Plan: {a.plan}  ")
    if a.note:
        lines.append(f"Note: {a.note}  ")
    if a.checks:
        lines.append(f"Checks: {a.checks}  ")
    found = [(name, c) for name, path in repos().items() for c in commits(path, since, a.until)]
    if found:
        lines += ["Commits:"] + [f"- {name} {c}" for name, c in found]
    out = DIR / f"{when:%Y-%m}.md"
    head = "" if out.exists() else f"# Stage reports {when:%Y-%m}\n\nAppend-only, newest last (tools/report.py).\n\n"
    with out.open("a") as f:
        f.write(head + "\n".join(lines) + "\n\n")
    if not a.until:
        STATE.write_text(json.dumps({"at": now.isoformat(timespec="seconds")}) + "\n")
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"report: {shown} ({len(found)} commits)")
    return 0


def last(_a) -> int:
    files = sorted(DIR.glob("*.md"))
    files = [f for f in files if f.name != "README.md"]
    if not files:
        print("no reports yet")
        return 1
    text = files[-1].read_text()
    print(text[text.rfind("\n## ") + 1:].rstrip())
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("title")
    s.add_argument("--plan")
    s.add_argument("--note")
    s.add_argument("--checks")
    s.add_argument("--since", help="ISO time; default: the previous entry")
    s.add_argument("--until", help="ISO time, for a backfill (does not move the previous-entry mark)")
    sub.add_parser("last")
    a = p.parse_args(argv)
    return add(a) if a.cmd == "add" else last(a)


if __name__ == "__main__":
    sys.exit(main())
