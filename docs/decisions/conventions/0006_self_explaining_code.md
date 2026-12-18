# Decision 0006: Self-explaining code without docstrings or explanatory comments

Decided by: Thomas Han, maintainer. Status: accepted, 2026-12-18. Implements issue #37.

## Context

The repository already followed the `holon-agentic-coder` self-explaining code convention by practice (no docstrings,
and only `# why:` comments where code alone cannot show the reason), but no CI check enforced it. Issue #37 proposed
recording this as conventions decision 0003, which was already taken before this story ran; per
[workflows](../../../.agents/workflows.md), this record takes the next free number `0006`.

## Decision

- **No docstrings.** Module, class, function and async function docstrings are forbidden in tracked Python files. Names
  carry the intent.
- **Only `# why:` comments and machine directives.** Comments in tracked `*.py`, `*.yml`, `*.yaml`, `*.toml` and `*.tf`
  files are rejected unless they open with `# why:` (including consecutive continuation lines at the same column) or are
  machine directives (`noqa`, `type:`, `pragma:`, `fmt:`, `shellcheck`, `ruff:`, `pyright:`, or a line-1 `#!` shebang).
- **Whole-tree check in CI.** `scripts/check_self_explaining_code.py` checks every tracked file on every pull request in
  `.github/workflows/test-hygiene.yml`.

## Alternatives rejected

**Diff-based check (`holon-agentic-coder` legacy form).** Unnecessary here because the entire tree already complies.

**Ruff `D` / comment rules alone.** Ruff does not cover YAML, TOML or OpenTofu files and does not distinguish `# why:`
comments from arbitrary prose.

## Consequences

Every tracked Python, YAML, TOML and OpenTofu file stays free of docstrings and narrative comments, and new `# why:`
comments explain non-obvious constraints rather than restating what the code does.

## Triggers to revisit

If a public library API is extracted and needs generated reference docstrings, revisit with an explicit scope rule.
