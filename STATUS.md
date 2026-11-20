# Status

- **Stage:** S0 — spike
- **Next task:** S0-03 model format (YAML registers + behaviour), then S0-06 scenario runner
- **Last updated:** 2026-11-20

## Done

- Repository created from Verino phase C (Verino decision D-049): design draft, lessons from Verino,
  S0 plan, Renode spike copied from Verino `tests/renode`.
- S0-01: the spike passes 8/8 from this repository.
- S0-02: Verino's BME280 driver on Renode reads an external Python model over a socket bridge; input
  change and negative twin pass; Renode I2C gaps recorded in docs/lessons.md.

## Open questions

- Public name (T-007), checked before S2.
- LabWired: engine or rival (S0-05).

## Blocked / needs the maintainer

- Downloading Espressif QEMU, LabWired or a newer Renode (S0-04, S0-05).
