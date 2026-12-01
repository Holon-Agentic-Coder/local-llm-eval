# Workflows

The pipeline follows the conventions of `holon-agentic-coder` in its minimal form, so a failing check reads the same in
both repositories. Every workflow file is kebab-case, as
[conventions decision 0001](../../docs/decisions/conventions/0001_file_naming.md) records.

| Workflow            | Trigger                                                                                                         | What it does                                                                                                                                                                                                       | Checks it reports                                               |
| :------------------ | :-------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------- |
| `lint-and-test.yml` | push to `main`, `pull_request` typed `[opened, synchronize, reopened, labeled, unlabeled]`, `workflow_dispatch` | `uv sync --locked`, `ruff check .`, `ruff format --check .`, `prettier --check "**/*.md"`, then `pytest -m "not integration_test"` with a junit report uploaded for 14 days, on `ubuntu-latest` and `macos-latest` | `lint-and-test (ubuntu-latest)`, `lint-and-test (macos-latest)` |
| `repo-config.yml`   | `workflow_dispatch` only                                                                                        | Plans, and on request applies, the repository and board configuration; see [Repository configuration](../../docs/knowledge/repo_config.md)                                                                         | none on pull requests                                           |
| `issue-labels.yml`  | `issues: [opened]`                                                                                              | Fails when an issue is opened without a label, the standing rule from issue #2                                                                                                                                     | none on pull requests                                           |

## Conventions

- **Least privilege.** `permissions: contents: read` at the top; `issue-labels.yml` reads only its event payload and
  takes `permissions: {}`. A job widens its permissions only where a step needs more.
- **Concurrency.** Pull requests group by `head_ref` and cancel the superseded run; pushes group by `ref` plus SHA and
  never cancel, so a later `main` push never evicts a pending one.
- **Toolchain.** `astral-sh/setup-uv` with Python `3.13`, the same pin as `.python-version` and `requires-python`, and
  `enable-cache: true`; dependencies come from the committed `uv.lock` through `uv sync --locked`.
- **Marker discipline.** Tests that need a real inference server or Apple Silicon hardware carry `integration_test`.
  Hosted runners exclude them by marker, both in `pyproject.toml` and on the command line, never by an `if:`.
- **Timeouts.** Every job sets `timeout-minutes`: 10 for `lint-and-test`, 5 for `issue-labels`.

## Wall-time ceiling

The whole pipeline on a pull request stays **under three minutes** of wall time, both operating-system legs running in
parallel. A leg passing three minutes is a regression to investigate, and the trigger to adopt test sharding below.
`timeout-minutes: 10` is only the backstop against a hung job, not the budget.

## Required checks

`lint-and-test (ubuntu-latest)` and `lint-and-test (macos-latest)` are the checks for the `main` ruleset to require.
Because the plan gate refuses ruleset updates, they are added through the API and then mirrored in
`terraform/ruleset.tf`. `issue-labels` runs on issues, never on a pull request commit, so it cannot be a required status
check: requiring it would block every merge.

## Deferred

These parts of the `holon-agentic-coder` pipeline are left out on purpose. Each is adopted when its condition holds.

| Deferred                                                                           | Adopt when                                                                                           |
| :--------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------- |
| CI timing gate (`ci_timing_gate.py`, 5-run medians, per-OS minimum deltas)         | The suite has a week of run history on `main` to compare against                                     |
| Test sharding and `pytest -n auto --dist worksteal`                                | A leg passes the three-minute ceiling                                                                |
| Bookkeeping-only push gate, ledger invariants, ledger promotion                    | The repository gains ledgers; none are invented to satisfy a workflow                                |
| macOS relevance gate                                                               | There is enough path history to tell which changes are platform-sensitive                            |
| Docker, image build and `make` workflows                                           | There is something to containerise or build                                                          |
| Stress suite and nightly schedules                                                 | The harness runs a benchmark end to end                                                              |
| The `scripts/` bookkeeping chain and composite actions                             | Bookkeeping of the kind they serve applies here                                                      |
| Attribution-trailer check (`test-commit-trailers.yml`, `check_commit_trailers.py`) | The first add-on after this pipeline; until then the ruleset's `commit_message_pattern` rejects them |
| Self-hosted macOS runner for `integration_test`                                    | The maintainer decides where hardware-bound runs execute; until then they stay manual                |
