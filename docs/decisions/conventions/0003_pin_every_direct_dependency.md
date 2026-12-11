# Decision 0003: every direct dependency is pinned to an exact version

Decided by: Thomas Han, maintainer, in #61. Status: accepted, 2026-12-11.

## Context

The first runtime dependency, `jsonschema`, arrived in #68 as `jsonschema>=4.26.0`, while the dev group already pinned
exact versions (`pytest==9.2.0`, `ruff==0.17.6`) and the build backend was unpinned (`hatchling`). `uv.lock` fixes the
resolved versions for `uv sync --locked`, but `pyproject.toml` still allowed any newer release wherever the lock is not
used: a fresh `uv lock`, a `uv build`, or an install from the source tree.

## Decision

**Every direct dependency in `pyproject.toml` is pinned with `==` to one exact version** (maintainer, 2026-12-11). That
covers `[project] dependencies`, every `[dependency-groups]` group and `[build-system] requires`. Transitive
dependencies stay pinned by the committed `uv.lock`. Applied in the same change: `jsonschema==4.26.0` and
`hatchling==1.33.0`.

A version moves only through a pull request that changes the pin, which Dependabot's weekly grouped version updates open
([project_config decision 0005](../project_config/0005_dependabot_version_updates.md)).

## Alternatives rejected

**Lower bounds (`>=`) with the lock as the only pin.** It is the usual style for libraries that others install, but this
repository is an application whose numbers must be reproducible, and a lower bound lets a re-lock or a build pick up a
release nobody reviewed.

**Compatible-release bounds (`~=`).** A minor release can still change behaviour that a benchmark measures, and the pin
would no longer say which version produced a result.

## Consequences

Every upgrade is an explicit, reviewed diff to `pyproject.toml` and `uv.lock`. Dependabot raises the pins itself, so
pinning costs one grouped pull request a week rather than manual work. A new dependency is added with its exact version;
`test_every_direct_dependency_is_pinned_exactly` in `tests/test_project_config.py` fails on any requirement that is not
an exact `==` pin.

## Triggers to revisit

The package is published for others to install as a library, where exact pins would conflict with their environments.
