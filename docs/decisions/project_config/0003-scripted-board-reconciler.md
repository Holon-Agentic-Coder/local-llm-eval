# Decision 0003: the board is reconciled by a script, not declared in HCL

Decided by: Thomas Han, maintainer, in issue #15 and epic #2. Status: accepted, 2026-12-01. Implements issue #15.

## Context

[Repository configuration](0001-opentofu-repository-configuration.md) is declared in OpenTofu. The board
is not covered by it: `ProjectV2` appears 0 times in the source of `integrations/github`, its four `*_project`
resources are Projects classic, which GitHub retired in May 2024, and no Terraform provider knows the `PVTSSF` field ids
of Projects v2. The board is 16 fields, 5 views and 17 items.

## Decision

**The board stays scripted** (maintainer, issue #15): a declaration in `board/board.json` and a reconciler in
`board/reconcile.py`, outside OpenTofu. The issue fixes four constraints, all of which the script keeps:

- The declaration keys on names, and ids are resolved at run time.
- No field is ever recreated, since that loses every item's value; the reconciler adds and updates only.
- `Status` is written only when empty, so a column a person or agent chose is never overwritten.
- Auto-add and board grouping have no mutation; they are declared and their drift is reported, never silently skipped.

The rest is this implementation's choice, not the maintainer's:

| Choice                                                                   | Why                                                                                                                                                                                                                                  |
| :----------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `board/` beside `terraform/`                                             | `terraform/` is the OpenTofu root module; the board is not HCL                                                                                                                                                                       |
| JSON declaration                                                         | The same format as the residual declarations, readable by Python without a dependency                                                                                                                                                |
| The project found by title, and only `create` makes one                  | The project number is an id GitHub mints; `apply` refusing a missing project stops a web-UI rename from producing a second board                                                                                                     |
| Undeclared fields, options, views, links and workflows reported as drift | The declaration stays complete without the reconciler ever deleting                                                                                                                                                                  |
| Workflows and grouping verified by reading                               | Both turned out readable on this tenant (`ProjectV2.workflows`, `ProjectV2View.groupByFields`), so they are compared, not merely listed as unverifiable                                                                              |
| `BOARD_TOKEN`, not `REPO_CONFIG_TOKEN`                                   | Least privilege: organisation **Projects: Read and write** stays out of the token that holds repository **Administration**; `GITHUB_TOKEN` cannot find the board by title ([probe](../../knowledge/board_config.md#in-the-workflow)) |
| `apply` exits `0` with not-settable drift remaining, `plan` exits `2`    | `apply` answers whether every possible write succeeded, `plan` whether the board matches; failing `apply` on hand-only drift would fail every run. It matches `residual.py`, and `apply` prints what is left                         |

## The tenant schema, read by introspection

Measured on 2026-12-01 against this organisation:

| Need                    | What the schema has                                                                                                                                                             |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A view's visible fields | `ProjectV2View.configuration.visibleFields`, the pair of `ProjectV2ViewConfigurationInput.visibleFieldIds`; `ProjectV2View.fields` lists a different set and order              |
| View mutations          | `createProjectV2View` takes name, layout and configuration but no filter; `updateProjectV2View` takes name, layout, filter and configuration. Neither takes grouping or sorting |
| Option updates          | `updateProjectV2Field` replaces the whole option list; `ProjectV2SingleSelectFieldOptionInput` carries an optional `id`                                                         |
| Field types             | `ProjectV2FieldConfiguration` also has `ProjectV2MultiSelectField`; `createProjectV2Field` creates only `ProjectV2CustomFieldType`                                              |
| Workflows               | readable through `ProjectV2.workflows`; the only mutation is `deleteProjectV2Workflow`                                                                                          |

## Alternatives rejected

**A custom Projects v2 Terraform provider** (maintainer, issue #15): Go, an acceptance-test organisation because Projects
v2 has no sandbox, registry publishing and permanent maintenance against a moving schema, for one board.

**Authoritative collections with deletion.** Sending only the declared options would delete undeclared ones together
with the `Status` of every card carrying them. Reporting instead of deleting keeps every destructive act a human one.

## Consequences

Removing a field, option or view from the declaration does not remove it from the board; the plan reports it as
undeclared until it is removed by hand. A recreation from the files reads back identically apart from four manual steps
no API can perform (issue #15, first acceptance criterion as reworded on 2026-12-01): removing GitHub's default `Todo`
and `In Progress` `Status` options and default `View 1` view, grouping `Team items` by `Status`, enabling "Auto-add to
project" in the Workflows page, and linking the repository. GitHub links a project only to a repository with the same
owner, so under a scratch owner the link cannot exist; the reconciler reports it as not settable instead of attempting
it.

`apply` depends on `updateProjectV2Field` honouring option ids. That is the one write that could lose values; the
scratch-owner run on 2026-12-01 changed an option's description through it and every option id and every card's
`Status` stayed unchanged.

## Triggers to revisit

A Projects v2 provider appearing, or the estate acquiring enough boards to amortise one (maintainer, issue #15): the
declaration is the same object graph, so folding it into HCL is re-plumbing. A mutation for project workflows or view
grouping, which moves those two from reported to reconciled.
