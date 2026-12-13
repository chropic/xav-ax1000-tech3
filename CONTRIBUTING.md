# Contributing

This is an evidence-first reverse-engineering repository. A change is useful
only if it makes a claim reproducible or corrects one.

## Before changing anything

1. Read [README.md](README.md), [AGENTS.md](AGENTS.md), and
   [docs/status.md](docs/status.md).
2. Use stock `LSO1272` v1.27 only:
   `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
3. Do not flash, touch a device, or generate USB traffic as part of this
   repository's test loop.

## Evidence rules

- Every new claim names the stock address, the fixture, and the mocked
  boundary. "The function exists" is not reachability.
- Seeded state, injected events, manual callbacks, and mocked queues are
  bounded evidence. Do not present them as a wired path.
- Keep technology ID, source ID, and projected-UI ID distinct.
- A fixture that stubs the consumer cannot claim the consumer's gate.
- Do not patch around a missing runtime input. A patch requires the earliest
  proven wrong decision on a stock path.
- Never reuse `0x4C7F4`, `0x4C820`, or `0x320` as code caves; they are live.

## Fixtures

- Add focused cases to an existing trace when possible; keep the twelve
  required fixtures green with `./scripts/run_fixtures.sh`.
- Resolve the image from the repository root and assert its SHA-256.
- Print a clear `PASS`/`OK` line and a short boundary statement.
- Record new stubs or seeds in the docstring and in the relevant gate document.

## Documentation

- Update [docs/status.md](docs/status.md) when a gate changes.
- Put durable detail in the gate page, not in the README.
- Keep history in `docs/history/`; do not rewrite old results to look current.
- Prefer a table or a short list over a narrative repeat of the same finding.

## Artifacts

Do not commit Sony firmware, extracted `main_16.bin` images, modified FIRs,
string dumps, or comparison JSON. `firmwares/` and `research/` are ignored for
that reason. Commit only analysis, scripts, and documentation.

## Pull requests

State the exact command run, the image hash, the observed result, and what is
still mocked. A PR that only adds a speculative patch without a failing stock
check will be rejected.
