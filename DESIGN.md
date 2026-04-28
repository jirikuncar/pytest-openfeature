# pytest-openfeature: design

Status: draft
Author: Jiri Kuncar
Last updated: 2026-04-27

## Goal

A pytest plugin that resolves registered pytest configuration values (both ini
and CLI options) from an OpenFeature-compatible provider before the rest of the
plugin chain consumes them.

Primary motivating use case: drive `--randomly-seed` (from `pytest-randomly`)
from a central feature-flag service so a fleet of CI runs can be steered to a
common seed, rolled out gradually, or rolled back without code changes.

## Non-goals

- Per-test feature flags. (Use OpenFeature directly inside tests for that.)
- A pytest-specific OpenFeature provider implementation. We consume any
  spec-compliant provider.
- Mutating values mid-session. Resolution happens once, at startup.
- Synchronising values across xdist workers via the network. Workers inherit
  the controller's resolved values.

See the project README for a usage-oriented description and
`src/pytest_openfeature/_plugin.py` for the implementation.
