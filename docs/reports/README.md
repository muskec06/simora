# Stage reports

What each work stage delivered: title, plan item, a short note (decisions, measurements, open points), the
checks that ran and the commits in simora, verino and verino-drivers. One file per month, newest entry last.

- Write: `python tools/report.py add "<title>" --plan "S3-04b step 5" --note "..." --checks "..."`.
  The tool finds the commits since the previous entry itself.
- Read: open the month file, or `python tools/report.py last` for the newest entry.
- Agents do not load these files at the start of a session; `STATUS.md` is the summary to start from.
