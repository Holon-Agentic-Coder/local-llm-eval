# Decision 0005: ty and pyright both gate CI, at their shipped defaults, pinned through uv

Decided by: pi (agent), implementer, in #74. Status: accepted, 2026-12-11. The maintainer directed on 2026-12-11 that
#72 not merge until type guardrails land and named `ty` and `pyright`; the choices below are the implementer's.

## Context

#72 adds the first substantial Python body to the repository: the result-record validator, the Ollama pilot and the
engine sequencer, roughly 600 lines under `src/` plus the board and terraform scripts. CI enforced `ruff check` and
`ruff format`: style, imports, lint patterns — but nothing checked types, and the record code is dict-shaped at its
edges. The first adapter (#3) multiplies that surface, so the guardrail lands before the adapters do.

## Decision

- **Both checkers gate.** `ty` and `pyright` both run on every pull request in `test-hygiene.yml`; a violation fails the
  `hygiene` check. The maintainer named both, and dropping one would need a stated reason.
- **Shipped defaults.** Neither checker carries a config file yet: `ty check` and `pyright` run as installed. The
  current tree passes both at their defaults (seven findings were fixed instead of configured away), so a config would
  only weaken what the defaults already catch. Strictness ratchets by a later decision if the defaults prove too soft.
- **Pinned through uv.** `ty==1.4.0` and `pyright==1.1.414` join the dev dependency group, so both arrive through the
  committed `uv.lock` like every other direct dependency
  ([conventions decision 0003](0003_pin_every_direct_dependency.md)). The `pyright` PyPI package brings its own Node
  runtime through `nodeenv`, so the hygiene job needs no Node setup for it.
- **The linter stays ruff.** This decision adds type checking beside `ruff check` and `ruff format`, not instead of
  them. The hygiene workflow keeps the `holon-agentic-coder` step shape — lock freshness check, then lint, then format,
  then the new type checks — so a failing check reads the same in both repositories.

## Evidence

Run against the tree at `b376056` (main before #72): `ty` reported 7 diagnostics and `pyright` 7 errors, in three files
— an un-narrowed `spec_from_file_location` result in two test modules, a redeclared closure in `board/reconcile.py`, and
`Draft202012Validator` (a `create()`-generated class, not nameable as a type by `ty`) used as a return annotation. All
were fixed rather than suppressed: an `assert` narrowing in the two test loaders, a renamed closure (`fill_status`), and
the annotation moved to `jsonschema.protocols.Validator`, the real Protocol the draft validator implements. After the
fixes both checkers report zero.

## Alternatives rejected

**One checker only.** `ty` is faster and shares Astral's release train with the pinned ruff, but `pyright` is the more
established strictness reference, and the maintainer named both; running one invites the question of what the other
would have caught.

**mypy.** Not asked for, a third rule set to reconcile, and it would not have been the pinned-Astral pairing.

**A config file at ship time.** With zero findings at defaults, a config can only exclude. The first real config comes
with the first ratchet, and states what it relaxes.

**Suppressing the seven findings** with ignore comments or per-rule off switches. Each finding was a true statement
about the code; silencing them would have made the gate decorative on the day it arrived.

## Consequences

Every pull request runs two type checkers; the hygiene job gains roughly ten seconds warm. `uv.lock` grows by the two
pins plus `nodeenv` and `typing-extensions`. Version bumps are Dependabot-free like the other dev pins — a manual
`uv add --dev ty==<new> pyright==<new>` with the changelog read first.

## Triggers to revisit

A rule in either checker proves noisy enough to warrant a config, a stricter mode becomes worth the ratchet once #72's
larger tree is under the gate, or one checker's findings become a strict superset of the other's for long enough that
running both stops paying for itself.
