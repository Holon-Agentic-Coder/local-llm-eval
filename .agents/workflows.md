# Workflows

How work moves through this repository. These rules apply to everyone working here, people and agents alike.

## The Projects board

Work is tracked on the organisation Projects board
[local-llm-eval](https://github.com/orgs/Holon-Agentic-Coder/projects/1).
Every open issue of this repository has a card on it, and its **Status** column says where the work stands.

| Status          | Means                                                                                                                | A card enters it when                                                                         | Moved by                                                                      |
| :-------------- | :------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------- |
| **Backlog**     | Recorded, not yet ready to start: scope, acceptance criteria or a decision is still missing                          | The issue is opened                                                                           | "Auto-add to project" adds the card; "Item added to project" sets **Backlog** |
| **Ready**       | Can be started now: acceptance criteria written, no open `needs-decision` label, nothing it is blocked on still open | The last missing piece is settled                                                             | Whoever settles it                                                            |
| **In progress** | Someone is working on it                                                                                             | Work starts: the first commit, branch, investigation or pull request for the story            | Whoever starts the work, at once                                              |
| **In review**   | The change is complete and waiting on review or merge                                                                | Its pull request is open and the author considers it done, including while a review loop runs | The pull request's author                                                     |
| **Done**        | Finished                                                                                                             | The issue is closed, by a merged pull request or by hand                                      | The project's "Item closed" workflow; nobody moves it by hand                 |

A card can skip columns: a story picked up straight from **Backlog** goes to **In progress**, and **Done** can follow
any column when an issue is closed. A card moves back when the facts change: **In review** returns to **In progress**
only when the author takes the pull request back for rework outside a review loop (while a loop runs, the card stays in
**In review**, including through its change requests), and **Ready** returns to **Backlog** when a new decision turns
up. Epics follow the same columns and stay **In progress** while any of their stories is open.

A card left in an earlier column while its story is further along misreports the board, so a move happens as soon as its
condition is met. The **In progress** rule is a maintainer decision (Thomas Han, 2026-12-01); the other definitions are
this repository's working convention and change by pull request.

Moving a card needs a token with the `project` scope, for example after `gh auth refresh -s project`.

## Decision records

From conventions decision 0001 on, every decision about how this repository works is recorded in `docs/decisions/`,
in the same pull request as the change it decides. That covers a maintainer's ruling, a design choice with alternatives,
and a reversal of an earlier record. These instructions are a maintainer decision (Thomas Han, 2026-12-01) taken in the
same change that adopted the rule, so, like rulings made before it such as the **In progress** rule above, they have no
record yet.

- **Where.** `docs/decisions/<area>/NNNN_<slug>.md`. Repository and board configuration decisions are in
  `project_config`; decisions about how we work, such as file naming, are in `conventions`. A new area gets its own
  snake_case directory only when no existing area fits.
- **Numbering.** Four digits, sequential within the area, never reused. The next record takes the highest number plus
  one. A merged record keeps its number. Outside its own area, cite a record with its area and a link, for example
  [project_config decision 0001](../docs/decisions/project_config/0001_opentofu_repository_configuration.md).
- **Name.** The slug is snake_case and says what was decided, for example `0002_throwaway_state.md`.
- **Header.** `# Decision NNNN: <the decision as a statement>`, then one line:
  `Decided by: <name>, <role>[, in <issue or epic>]. Status: accepted, <YYYY-MM-DD>.`, followed by
  `Implements issue #N.` when it closes an issue and `Amends decision NNNN.` or `Supersedes decision NNNN.` when it
  changes an earlier record.
- **Sections.** `## Context`, `## Decision`, `## Alternatives rejected`, `## Consequences` and
  `## Triggers to revisit`. Topic sections, and `## Evidence` when measurements drove the choice, go between
  `## Decision` and `## Alternatives rejected`; `## Revisions` goes just before `## Triggers to revisit`.
- **Attribution.** A maintainer's ruling names the maintainer and the date. A choice made while implementing says so in
  so many words, and is never credited to the maintainer.
- **Changing a decision.** Never rewrite the substance of an accepted record; renames, link and path changes,
  `## Revisions` rows and the status change below are the only edits it takes. Add a new record whose header ends with
  `Amends decision NNNN.` when it changes part of the old one, or `Supersedes decision NNNN.` when it replaces all of
  it. Then add a row naming the new record to the old record's `## Revisions` table (`| Date | Decision | Decided by |`;
  when creating it, its first row is the record's own decision), as project_config decision 0001 does for 0002. An
  amended record stays `accepted`; a superseded one's status becomes `Status: superseded by NNNN, <YYYY-MM-DD>.`
- **Where the rule lives.** A rule people follow day to day goes in this file or in `docs/knowledge/`. The decision
  record keeps the reasons and the rejected alternatives, and the two link to each other.

## Naming

Each kind of file has one convention. A new name follows the row it belongs to.

| What                                                           | Convention          | Example                                                                                       | Why                                                                                                       |
| :------------------------------------------------------------- | :------------------ | :-------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------- |
| GitHub Actions workflows in `.github/workflows/`               | kebab-case          | `repo-config.yml`                                                                             | Matches `holon-agentic-coder` (`test-unit.yml`, `test-hygiene.yml`), so the two repositories read alike   |
| Names a tool or GitHub fixes                                   | exactly as required | `README.md`, `LICENSE`, `.terraform-version`, `.terraform.lock.hcl`, `.github/dependabot.yml` | The tool only finds the file under that name                                                              |
| Everything else: directories, Markdown, Python, JSON and tests | snake_case          | `docs/decisions/project_config/0002_throwaway_state.md`, `terraform/plan_gate.py`             | Python modules cannot contain `-` and pytest collects `test_*.py`, so one style covers every file we name |

Names that live on GitHub rather than in files, such as the `repo-config` environment and labels, are not covered by
these rules. Decided by Thomas Han, maintainer, 2026-12-01; the reasons and the rejected alternatives are in
[conventions decision 0001](../docs/decisions/conventions/0001_file_naming.md).
