#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# ruff + unit tests + licence headers + document limits. Prints summaries only; details go to /tmp.
set -o pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
bad=0

ruff check --quiet --output-format concise . >/tmp/simora-ruff.log 2>&1 \
  && echo "ruff: ok" || { head -20 /tmp/simora-ruff.log; echo "ruff: failed"; bad=1; }

python3 -m pytest tests -q -n auto -p no:cacheprovider >/tmp/simora-tests.log 2>&1 \
  || { grep -E '^(E  |FAILED|ERROR)' /tmp/simora-tests.log | head -30; bad=1; }
echo "tests: $(tail -1 /tmp/simora-tests.log)"

# every .py, .cs and .sh file carries the header in its first three lines (CLAUDE.md "Licence")
missing=$(git ls-files -co --exclude-standard '*.py' '*.cs' '*.sh' | while read -r f; do
  [ -s "$f" ] && ! head -3 "$f" | grep -q 'Copyright (C) 2026 Mustafa Keceli' && echo "$f"; done)
[ -n "$missing" ] && { echo "missing licence header:"; echo "$missing" | head; bad=1; }

# documents read at every session start stay short
limit() { n=$(wc -l <"$1"); [ "$n" -le "$2" ] || { echo "$1: $n lines, limit $2"; bad=1; }; }
limit docs/STATUS.md 120; limit docs/DECISIONS.md 75; limit CLAUDE.md 140
for l in $(grep -oE '\]\(steps/[^)]+' docs/STATUS.md | cut -c3-); do
  [ -f "docs/$l" ] || { echo "docs/STATUS.md: $l does not exist"; bad=1; }; done

[ $bad = 0 ] && echo "check: ok" || { echo "check: FAILED"; exit 1; }
