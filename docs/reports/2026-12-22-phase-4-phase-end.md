# Simora progress report — 2026-12-22 — phase 4 phase end

## Summary
Every scenario and its failing twin behaves as it must on fresh machines, in one run started by hand. The large modules
are split and the workbench tells the truth about its inputs. Main finding: the defects left were in the checks and
the page, not in the engines: 16 examples stopped because parallel builds installed packages into each other.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 00 restructure | da88ceb | rules, status, steps, licence, CI |
| 01 driver evidence | 4593076 | every driver marked `sim` names a model and a run |
| 02 full regression | bc3d6d7, 2b227ef | 8 parallel parts in GitHub Actions; the rest of checks/ci.sh |
| 03 F411RE GPS | 660fdce | cause was a clock default; pace check added |
| 04 evaluation | eb012b3 | Haiku 5.5: 12 of 12 tasks, as session subagents |
| 05a–d splits | 118c968 … 18717e8 | runner, app, live and the page in topics, definitions unchanged |
| 05e workbench fixes | 52face0 | six points of the page review, with a check that the old page fails |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 471 passed, 6 skipped | first report in this format |
| Scenarios and twins that behave as they must | 327 of 327 at bc3d6d7, 41 min | 16 of 62 names stopped |
| Same, for the models changed after that run | 74 of 74 | |
| Board checklists in simulation | 13, and 9 twins that fail | |
| Models twin-checked / hardware-compared | 39 / 0 | |

## New decisions
- T-015 licence, T-018 layout, T-019 CI, T-020 no OpenRouter from sessions, T-021 full run in Actions.

## Risks and open points
- Nothing has been compared with hardware → phase 5, needs the owner's boards.
- Actions minutes count once the repository is private → the full run starts by hand only.
- The LabWired pairs did not run: their device files are not installed → skipped with a line, second engine only.

## Next
- 5/01 rest of the workbench review; 5/02 kit for the first board run; 5/03 first boards.
- Needed from the user: which boards and sensors are at hand.
