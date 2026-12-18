# Workflows

The pipeline follows the conventions of `holon-agentic-coder` in its minimal form, so a failing check reads the same in
both repositories. Every workflow file is kebab-case, as
[conventions decision 0001](../../docs/decisions/conventions/0001_file_naming.md) records.

| Workflow                   | Trigger                                                                                                                        | What it does                                                                                                                                            | Checks it reports     |
| :------------------------- | :----------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------ | :-------------------- |
| `test-hygiene.yml`         | push to `main`, `pull_request` typed `[opened, synchronize, reopened, labeled, unlabeled]`, `merge_group`, `workflow_dispatch` | `uv sync --locked`, `uv lock --check`, `ruff check .`, `ruff format --check .`, `ty check`, `pyright`, `prettier --check "**/*.md"`, on `ubuntu-latest` | `hygiene`             |
| `test-unit.yml`            | the same as `test-hygiene.yml`                                                                                                 | `uv sync --locked`, then `pytest -m "not integration_test"` with a junit report uploaded for 14 days, on `macos-latest` only                            | `test (macos)`        |
| `test-commit-trailers.yml` | the same as `test-hygiene.yml`                                                                                                 | `python3 scripts/check_commit_trailers.py` over the PR or merge-group commit range (or `HEAD`), on `ubuntu-latest`                                      | `commit-trailers`     |
| `repo-config.yml`          | `workflow_dispatch` only                                                                                                       | Plans, and on request applies, the repository and board configuration; see [Repository configuration](../../docs/knowledge/repo_config.md)              | none on pull requests |
| `issue-labels.yml`         | `issues: [opened]`                                                                                                             | Fails when an issue is opened without a label, the standing rule from issue #2                                                                          | none on pull requests |

## Conventions

- **Least privilege.** `permissions: contents: read` at the top; `issue-labels.yml` reads only its event payload and
  takes `permissions: {}`. A job widens its permissions only where a step needs more.
- **Concurrency.** Pull requests group by `head_ref` and cancel the superseded run; pushes and merge-queue runs group by
  `ref` plus SHA and never cancel, so a later `main` push never evicts a pending one.
- **Toolchain.** `astral-sh/setup-uv` with Python `3.13`, the same pin as `.python-version` and `requires-python`, and
  `enable-cache: true`; dependencies come from the committed `uv.lock` through `uv sync --locked`, whose freshness is
  itself a hygiene step.
- **Type guardrails.** `ty` and `pyright`, both pinned through the dev group, both gate at their shipped defaults; which
  checker gates what, and why, is in
  [conventions decision 0005](../../docs/decisions/conventions/0005_ty_and_pyright_gate_ci.md). Run them locally with
  `uv run ty check` and `uv run pyright`.
- **Marker discipline.** Tests that need a real inference server or Apple Silicon hardware carry `integration_test`.
  Hosted runners exclude them by marker, both in `pyproject.toml` and on the command line, never by an `if:`.
- **Platforms.** Hygiene checks give the same answer on any operating system, so they run on `ubuntu-latest`, where
  runners are plentiful. Unit tests run on `macos-latest` only, because the project measures LLMs on Apple Silicon for
  now (maintainer, 2026-12-03); there is no ubuntu test leg. The reasons and the rejected alternatives are in
  [conventions decision 0002](../../docs/decisions/conventions/0002_tests_on_macos_only.md).
- **Timeouts.** Every job sets `timeout-minutes`: 10 for `hygiene` and `test (macos)`, 5 for `issue-labels`.

## Wall-time ceiling

The whole pipeline on a pull request stays **under three minutes** of wall time, `hygiene` and `test (macos)` running in
parallel. Time spent queued for a hosted macOS runner is not counted, since it is outside the pipeline's control.
`scripts/check_ci_runtime_budget.py` checks this absolute 180-second ceiling per job as a `::warning::` (distinct from
the deferred 5-run median `ci_timing_gate.py` below). `timeout-minutes: 10` is only the backstop against a hung job, not
the budget.

## Required checks

The `main` ruleset requires `hygiene` and `test (macos)`, both from GitHub Actions (integration id 15368). Because the
plan gate refuses ruleset updates, they were added through the API and are mirrored in `terraform/ruleset.tf`.
`issue-labels` runs on issues, never on a pull request commit, so it cannot be a required status check: requiring it
would block every merge.

## Deferred

These parts of the `holon-agentic-coder` pipeline are left out on purpose. Each is adopted when its condition holds.

| Deferred                                                                   | Adopt when                                                                                                                                                                                                                         |
| :------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CI timing gate (`ci_timing_gate.py`, 5-run medians, per-OS minimum deltas) | The suite has a week of run history on `main` to compare against                                                                                                                                                                   |
| Test sharding and `pytest -n auto --dist worksteal`                        | A leg passes the three-minute ceiling                                                                                                                                                                                              |
| Bookkeeping-only push gate, ledger invariants, ledger promotion            | The repository gains ledgers; none are invented to satisfy a workflow                                                                                                                                                              |
| macOS relevance gate                                                       | A non-macOS test leg returns, as for unit tests on `ubuntu-latest` below, and there is enough path history to tell which changes are platform-sensitive                                                                            |
| Docker, image build and `make` workflows                                   | There is something to containerise or build                                                                                                                                                                                        |
| Stress suite and nightly schedules                                         | The harness runs a benchmark end to end                                                                                                                                                                                            |
| The `scripts/` bookkeeping chain and composite actions                     | Bookkeeping of the kind they serve applies here                                                                                                                                                                                    |
| Unit tests on `ubuntu-latest`                                              | A second platform is measured, for example Strata on Linux; the project measures LLMs on Apple Silicon for now (maintainer, 2026-12-03, [conventions decision 0002](../../docs/decisions/conventions/0002_tests_on_macos_only.md)) |
| Self-hosted macOS runner for `integration_test`                            | The maintainer decides where hardware-bound runs execute; until then they stay manual                                                                                                                                              |
