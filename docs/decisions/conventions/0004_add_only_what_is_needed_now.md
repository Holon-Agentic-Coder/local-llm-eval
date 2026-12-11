# Decision 0004: add only what is needed now

Decided by: Thomas Han, maintainer, in #61. Status: accepted, 2026-12-11.

## Context

#68 added a `[build-system]` table with `hatchling` and a `[tool.hatch.build.targets.wheel]` section so that the new
`src/local_llm_eval/` package would be installed into the environment, as #7 proposes. Nothing in this repository builds
a wheel or a source distribution, publishes a package or installs one; tests only need to import the code.

## Decision

**Nothing is added before something needs it** (maintainer, 2026-12-11). A dependency, tool, configuration section,
build step, workflow or abstraction lands in the change that first uses it, never earlier "because we will need it".
Applied in the same change: the `[build-system]` table and the hatch wheel configuration were removed, and pytest
reaches `src/` through `pythonpath = ["src"]` instead. The build backend comes back, pinned
([conventions decision 0003](0003_pin_every_direct_dependency.md)), in the change that first needs a build, for example
the console script #7 asks for.

## Alternatives rejected

**Keeping the build backend because #7 proposes an installed package.** #7 is a proposal for a layout that does not
exist yet. Installing the package buys nothing while the only consumer is the test suite, and it adds a dependency to
pin, update and review every week.

**Adding planned pieces early to avoid a later edit.** The later edit is small and comes with the reason it is needed;
an early one carries no reason, and it gets kept by habit even if the plan changes.

## Consequences

`uv sync` treats the project as virtual and installs only its dependencies; `local_llm_eval` is importable in tests
through pytest's `pythonpath`, and not from a bare `uv run python` outside pytest until a build backend is added. A
reviewer may ask of any addition what uses it now, and an addition with no current user is taken out.

## Triggers to revisit

Never wholesale. A specific addition that needs early groundwork, for example a migration that must land side by side
with what it replaces, says so in its pull request.
