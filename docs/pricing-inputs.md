# Pricing inputs for S3-06 (measured, 2026-12-02)

S3-06 prices plans "from the measured cost per session". This page collects what has been measured so the
maintainer can set plans and limits; it decides nothing. Two costs make up a session: the simulator (host CPU)
and the assistant (model tokens). The build service is a third, small one.

## Simulator: host CPU per live session

From `docs/history/phase-3.md` (2-vCPU host, `realtime: true`, spike `i2c-env`, Renode over stdin/stdout pipes):

| Board | Engine | CPU per virtual second | Memory | Start to first output |
|---|---|---|---|---|
| ESP32-C3 | QEMU riscv32 | 0.36 core | 38 MB (14 MB shared) | 0.24 s warm, 1.4 s cold |
| ESP32 | QEMU xtensa | 1.0 core | 112 MB | 3.3 s |
| BlackPill F411 | Renode 1.17 | 1.82 cores | 510 to 929 MB | 0.9 to 1.1 s (pool, platform preloaded) |

- A paused Renode session costs 0.13 core; after `hibernate_s` (30 s) it is saved (about 0.8 MB) and costs nothing
  until resumed (1.25 s warm). Paused QEMU sessions cost almost nothing.
- On CPU alone a 16-vCPU host holds about 40 C3, 15 ESP32 or 7 BlackPill sessions running at the same time.
- Formula: simulator cost per session-hour = cores x (host price per core-hour). With a price P per core-hour:
  C3 0.36 P, ESP32 1.0 P, BlackPill 1.82 P.

## Assistant: model cost per request

From the evaluation rounds with prompt v4 (rounds 10 to 14, `docs/evals/`, 36 runs per model on the harder
tasks: features added to working apps, a timing task, a RAM budget). One run = one user request carried to a
working build (the model's own tool calls, builds and checks included). Costs are what OpenRouter charged.

| Model | Cost per request (mean) | 90th percentile | Model calls | Builds | Wall time | Passed |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 (default) | $0.0117 | $0.0168 | 7.1 | 1.1 | 46 s | 36 / 36 |
| GLM-5.3 | $0.0432 | $0.0727 | 9.1 | 1.3 | 118 s | 36 / 36 (3 rerun after a harness fix) |
| Claude Sonnet 5.5 | about $0.16 (rounds 2 to 6, 24 runs) | | | | | 24 / 24 |

- Tokens per request (Haiku): about 92 k input, 5 k output; most of the input is the system prompt and tool
  answers sent again on every call. Prompt caching would cut it (not measured yet).
- Over all 14 rounds Haiku 5.5 passed 69 / 69 OpenRouter runs for $0.81 in total.

## Build service

151 builds in rounds 10 to 14: median 2.3 s, 90th percentile 7.7 s on the warm build base (first build of a board:
15 s BlackPill, about 2 min for an ESP-IDF board without the prebuilt base). A request needs 1.1 to 1.3 builds on
average with prompt v4.

## Putting them together (example, not a decision)

A user request of about one minute: the assistant (Haiku) about $0.012, the simulator during the request at
most one minute of one session (C3 0.006 P, BlackPill 0.03 P per core-hour price P), builds a few CPU seconds.
Below about $0.40 per core-hour (BlackPill; $2 for the C3) the model, not the simulator, is the larger part of a request;
an idle open session is the larger part of a long sitting, which is what pause and hibernation are for.

## Open for the maintainer

- Host price per core-hour (provider and region), so P becomes a number.
- Plan shape: requests per month, live minutes per month, boards per tier (BlackPill costs about 5 times a C3).
- Whether users may bring their own model key (the server already takes one key per provider).
