# Board configuration

The Projects v2 board of this repository, organisation project `local-llm-eval`, is declared in `board/board.json` and
reconciled by `board/reconcile.py` through the GitHub GraphQL API. OpenTofu has no Projects v2 resource, which is why
the board is scripted; the decision and its revisit triggers are in
[project_config decision 0003](../decisions/project_config/0003_scripted_board_reconciler.md). How the board is worked
day to day, including who moves a card, is in `.agents/workflows.md`.

## Layout

| Path                            | What it holds                                                                           |
| :------------------------------ | :-------------------------------------------------------------------------------------- |
| `board/board.json`              | The declaration, keyed by names only: no project number, field, option, view or item id |
| `board/reconcile.py`            | Reads the board, prints drift, and in `apply` or `create` mode adds and updates         |
| `board/tests/test_reconcile.py` | Runs the reconciler against GraphQL responses recorded from the live board              |
| `board/tests/fixtures/`         | The recorded `Owner`, `Board`, `Items` and `Issues` query responses                     |

`board/` sits beside `terraform/`, not inside it: `terraform/` is the OpenTofu root module, and keeping the board apart
keeps folding it into HCL, should a provider appear, a move rather than an untangling.

## What is declared

| Declared                              | Reconciled how                                                                                                                                                      |
| :------------------------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Project title                         | The lookup key: the project is found by exact title under `owner`. Never written                                                                                    |
| `public`, description, readme, closed | `updateProjectV2`, only the fields that differ                                                                                                                      |
| Fields and their type                 | A missing custom field (`TEXT`, `SINGLE_SELECT`, `MULTI_SELECT`, `NUMBER`, `DATE`) is created; a missing built-in field or a type change is reported, never written |
| Options of select fields              | `updateProjectV2Field` with the declared options in order, each carrying its live id, then every undeclared live option with its id                                 |
| Views                                 | Name, layout, filter and visible fields: a missing view is created, the rest updated in place with `updateProjectV2View`                                            |
| View grouping and sorting             | `group_by`, `vertical_group_by` and `sort_by` are read and compared; no mutation sets them, so a difference is reported, never written                              |
| Repository link                       | `linkProjectV2ToRepository` when the declared repository is not linked; under another owner the link is reported as not settable and never attempted                |
| Project workflows                     | Each declared workflow's `enabled` state is read and compared; no mutation enables one, so a difference is reported, never written                                  |
| Items                                 | Every open issue of `items.repository` has an item; an archived item counts as present and is never unarchived; a missing one is added with `addProjectV2ItemById`  |
| Item `Status`                         | Written as `default_status` only when empty; a non-empty `Status` is never touched                                                                                  |

Anything live and undeclared — a field, an option, a view, a linked repository, a workflow — is reported as
`undeclared: kept, never removed` and counts as drift.

## Not settable, and how drift is caught anyway

Two properties of issue #15 have no mutation. Both are now readable, so both are declared and verified rather than
assumed.

| Property                | Detection                                                                                                                                                                   |
| :---------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Auto-add for new issues | The `Auto-add to project` workflow is declared `true` and its `enabled` state is read. Its consequence, an open issue with no item, is also drift and `apply` adds the item |
| Board grouping and sort | `groupByFields`, `verticalGroupByFields` and `sortByFields` of each view are read and compared with the declaration                                                         |

Fix either in the project's web UI; the next plan confirms it.

## Commands

```bash
python3 board/reconcile.py plan    # 0 no drift, 2 drift, 1 failed; never writes
python3 board/reconcile.py apply   # adds and updates, then exits 0, also with not-settable drift left; 1 when the project is missing
python3 board/reconcile.py create  # apply, and also creates the project when no project has the declared title
BOARD_OWNER=scratch-org python3 board/reconcile.py create  # recreate the board under another organisation
```

The token goes in `GH_TOKEN`. `plan` needs the `read:project` scope (or, fine-grained, organisation **Projects: Read**)
and repository **Issues: Read**; `apply` and `create` need **Projects: Read and write**. `BOARD_OWNER` moves only the
project: issues, the repository link and item ownership always use the declaration's `owner`.

Exit codes are decided this way, and `apply` exits `0` on purpose even when only not-settable drift remains while `plan`
on the same board exits `2`. `plan` answers "does the board match the files?", `apply` answers "did every write the
reconciler can make succeed?". A not-settable difference can only be fixed by hand, so failing `apply` on it would fail
every workflow run until someone clicks in the web UI, and would make a refused write and a pending manual step look the
same. `apply` instead prints how many not-settable differences remain and that `plan` keeps exiting `2` until they are
fixed; the follow-up `plan` is the confirmation. `residual.py` uses the same split.

`apply` never creates a project: a project renamed in the web UI would otherwise be duplicated rather than found. Only
`create` does, and the workflow never runs it.

The reconciler resolves every id at run time and has no code path that deletes, unlinks, clears, archives or recreates
anything: no `delete*`, `unlink*`, `clear*` or `archive*` mutation appears in it, and a test asserts that. A field whose
type differs is reported as a migration to make by hand, because recreating it would lose every stored value.

Option ids are the only thing standing between an option update and lost `Status` values: `updateProjectV2Field`
replaces the whole option list, so every live option is sent with its id. An option drift line names each option that
differs and what differs, for example `option "Ready" description "a" -> "b"`, a missing option, or a changed order.

## Recreating the board

`create` recreates the project, its fields and options, its views and their visible field sets, and adds every open
issue. The recreation reads back identically to the original apart from four manual steps that no API can perform (issue
#15, first acceptance criterion):

1. Remove GitHub's default `Todo` and `In Progress` `Status` options and the default `View 1` view from the new project.
   `create` keeps them and reports them as undeclared, because the reconciler never deletes.
2. Set `Team items` to group by `Status`. View grouping cannot be written through the API.
3. Enable "Auto-add to project" in the project's Workflows page. A new project does not have it (`enabled null`), and
   workflows cannot be written.
4. Link the repository. GitHub only links a project to a repository with the same owner, so under a scratch owner
   (`BOARD_OWNER` other than `owner`) the link cannot exist: the reconciler reports it as not settable and never
   attempts it, and the rest of the run, items included, goes on. Under the repository's own owner `create` links it.

Until they are done, `plan` reports each one as drift and exits `2`.

## In the workflow

`repo-config` runs the board plan after the residual plan on every run, with `BOARD_TOKEN` as `GH_TOKEN`, and the board
apply after the residual apply only with `plan_only` cleared and `board_drift` true. A board plan that fails stops the
run before any apply. Without `BOARD_TOKEN` the board plan and apply are skipped with a warning and a note in the run
summary, so the repository half still runs before the secret exists.

`BOARD_TOKEN` is a secret of the `repo-config` environment, set up by hand: a fine-grained personal access token with
resource owner `Holon-Agentic-Coder`, organisation permission **Projects: Read and write**, and repository access to
`local-llm-eval` with **Issues: Read** and **Metadata: Read**. It is separate from `REPO_CONFIG_TOKEN` so that neither
carries the other's write access: the board token cannot change repository administration, and the repository token
cannot write organisation projects. A classic token needs the `project` and `repo` scopes.

A step before the board plan probes whether the workflow's own `GITHUB_TOKEN` can read organisation project 1, with
three read-only queries (the project, the organisation's project list, the project's items), and prints each answer and
exit code in the run summary. It never fails the run. Its answer, from plan-only run 46638001672 on 2026-12-01:
`GITHUB_TOKEN` reads board 1 by number, items included, but lists none of the organisation's projects (`totalCount: 0`),
and the reconciler finds the board by title through that list, so the board steps use `BOARD_TOKEN`. The probe stays so
that every run shows whether that answer still holds, the cue to revisit the separate token.

## Tests

```bash
uv run --no-project --with pytest pytest terraform/tests board/tests -q -p no:cacheprovider
```

The fixtures are the reconciler's own read queries answered by the live board on 2026-12-01, captured through
`reconcile.reconcile` in `plan` mode with a recording wrapper; regenerate them the same way, never by hand. Each test
edits a copy of them: a missing item, an emptied and a chosen `Status`, a changed field type, a missing field, option,
view or repository link, an undeclared field, option and view, a grouping difference, a disabled workflow, a missing or
ambiguous project, paginated items, and failed reads.

## Verified

| Check                                               | Result                                                                                                                                                                                                                                                                                                                                                                                       |
| :-------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `plan` against the live board, 2026-12-01           | `board Holon-Agentic-Coder/local-llm-eval (project 1): no drift`, exit `0`                                                                                                                                                                                                                                                                                                                   |
| `apply`, `create` and recreation on a scratch owner | Run 2026-12-01 under a throwaway organisation, recorded on #24: 15 issues added with `Backlog`, a second `apply` wrote nothing, an option description update kept every option id and every card's `Status`; the four manual steps above remained. The successful `apply` ran with `repositories: []`; the cross-owner link skip added afterwards is covered by unit test, not by a live run |
