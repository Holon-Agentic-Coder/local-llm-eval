# Decision 0002: unit tests run on macOS only and hygiene checks on ubuntu only

Decided by: Thomas Han, maintainer, in #5. Status: accepted, 2026-12-03.

## Context

The first pipeline (#27) ran lint and unit tests in one job, `lint-and-test.yml`, on an `ubuntu-latest` and
`macos-latest` matrix, as #5 asked. Two costs showed up at once. Hosted macOS runners are scarce: #27's first macOS run
queued for 17 minutes, and the lint steps spent that runner on checks that give the same answer on any operating system.
In one job, a lint failure also stopped the job before pytest ran, so a formatting slip hid the test results. The
project measures LLMs on Apple Silicon, so macOS is the platform whose test results matter.

## Decision

**Hygiene checks run on `ubuntu-latest` only and unit tests on `macos-latest` only; there is no ubuntu test leg**
(maintainer). Each is its own workflow with one job, reporting the checks `hygiene` and `test (macos)`. The file names
`test-hygiene.yml` and `test-unit.yml` were chosen while implementing, to match `holon-agentic-coder`, as
[conventions decision 0001](0001_file_naming.md) asks of workflows.

The working rule is kept in the [workflow README](../../../.github/workflows/README.md#conventions); this record keeps
the reasons.

## Alternatives rejected

**Keeping the `ubuntu-latest` and `macos-latest` test matrix.** It proves that no unit test secretly depends on
hardware, which #5 asked for, but the project measures LLMs on Apple Silicon for now and a second leg doubles the runs
for a platform nothing here targets.

**One combined lint and test job.** A lint failure hides the test results, and the lint steps hold a scarce macOS runner
for checks that are platform-independent.

## Consequences

#5's acceptance criterion "the suite passes on `ubuntu-latest`" is superseded: nothing checks that unit tests avoid
macOS-only behaviour. The `main` ruleset's required checks become `hygiene` and `test (macos)` after merge, added
through the API and mirrored in `terraform/ruleset.tf`. A macOS relevance gate, as `holon-agentic-coder` has, cannot be
adopted while `test (macos)` is the only test leg, since it would skip every unit test.

## Triggers to revisit

A second platform is measured, for example Strata on Linux, or hosted macOS runner queues make `test (macos)` the
pipeline's bottleneck.
