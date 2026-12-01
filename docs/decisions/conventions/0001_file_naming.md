# Decision 0001: file names follow one convention per kind of file

Decided by: Thomas Han, maintainer. Status: accepted, 2026-12-01.

## Context

File and directory names mixed `-` and `_`. Of the 41 tracked files, four names chosen in this repository used hyphens:
the workflow `.github/workflows/repo-config.yml` and project_config decision records 0001 to 0003. Every other directory
and file already used underscores. Some names are not ours to choose: GitHub and the tools look for `README.md`,
`LICENSE`, `.terraform-version`, `.terraform.lock.hcl` and `.github/dependabot.yml` under exactly those names.

## Decision

**Each kind of file has one convention, documented and applied consistently** (maintainer). A single style across every
file is not required.

| What                                                           | Convention          | Why                                                                                                                                   |
| :------------------------------------------------------------- | :------------------ | :------------------------------------------------------------------------------------------------------------------------------------ |
| GitHub Actions workflows in `.github/workflows/`               | kebab-case          | Matches `holon-agentic-coder` (`test-unit.yml`, `test-hygiene.yml`), so the two repositories read alike                               |
| Names a tool or GitHub fixes                                   | exactly as required | The tool only finds the file under that name                                                                                          |
| Everything else: directories, Markdown, Python, JSON and tests | snake_case          | Python modules cannot contain `-`, and pytest collects `test_*.py`, so it is the one style that fits every file this repository names |

Names that live on GitHub rather than in files, such as the `repo-config` environment and labels, are outside this
decision. The working rule is kept in [.agents/workflows.md](../../../.agents/workflows.md#naming); this record keeps
the reasons.

Applied in the same change: project_config decisions
[0001](../project_config/0001_opentofu_repository_configuration.md), [0002](../project_config/0002_throwaway_state.md)
and [0003](../project_config/0003_scripted_board_reconciler.md) were renamed to snake_case with `git mv`, and every link
to them was updated.

## Alternatives rejected

**kebab-case everywhere.** Python modules and test files cannot follow it, so it would need a permanent exception for
all code. That code is growing with the project structure (#7) and the benchmark drivers.

**snake_case everywhere, workflows included.** It would rename `repo-config.yml`, change the command that dispatches
it, and make this repository's workflows read differently from `holon-agentic-coder`'s, which #5 asks to avoid.

## Consequences

Renaming the workflow file is not needed. Only tool-fixed names and workflows may carry `-`, so a hyphenated name
anywhere else is a mistake a reviewer can see from the path alone.

## Triggers to revisit

`holon-agentic-coder` changing its workflow naming, or a tool this repository adopts that fixes a name outside the
exception list.
