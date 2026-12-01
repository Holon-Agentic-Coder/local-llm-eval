# Decision 0002: OpenTofu runs with throwaway state

Decided by: Thomas Han, maintainer. Status: accepted, 2026-12-01. Implements issue #17, guard 3. Amends decision 0001.

## Context

[Decision 0001](0001_opentofu_repository_configuration.md) kept state as the workflow artifact `terraform-state`. The
restore step called `actions/download-artifact@v4` without `run-id` or `github-token`, so it only saw artifacts from
the current run and `continue-on-error` hid the miss: every run already planned from empty state. Populated state
carries one hazard: a deleted `github_repository` block plans a repository deletion, because `prevent_destroy` lives in
the block it deletes and OpenTofu 1.13.10 has no `removed { lifecycle { deletion_protection = true } }`. Empty state
carries one constraint: with `import` blocks present, `tofu plan -detailed-exitcode` exits `2` whenever an import is
pending, so it cannot signal drift.

## Decision

**No persistent state, no backend, no artifact.** Every run plans from empty state and adopts every managed object
through an `import` block:

| Resource                                             | Import id                                             |
| :--------------------------------------------------- | :---------------------------------------------------- |
| `github_repository.this`                             | `local-llm-eval`                                      |
| `github_issue_labels.this`                           | `local-llm-eval`                                      |
| `github_repository_vulnerability_alerts.this`        | `local-llm-eval`                                      |
| `github_repository_dependabot_security_updates.this` | `local-llm-eval`                                      |
| `github_branch_default.this`                         | `local-llm-eval`                                      |
| `github_repository_ruleset.main`                     | `local-llm-eval:<numeric id>`, from `main_ruleset_id` |

The ruleset id exists only once the ruleset is created, and `integrations/github` 6.13.0 has no ruleset data source. The
workflow fills `main_ruleset_id` on every run from a read-only, paginated lookup of the repository ruleset named `main`,
so no id is recorded by hand. With no such ruleset the variable is empty, which leaves the import out and plans a
create.

Drift is read from `tofu show -json` of the saved plan, not from the exit code: any `resource_changes` entry whose
`change.actions` is not `["no-op"]` is drift, and an import that changes nothing is not. `terraform/plan_gate.py`
reports it as exit `2`, and the workflow applies only on that exit with `plan_only` cleared.

## The `main` ruleset and the provider token

Decided by: Thomas Han, maintainer, 2026-12-01.

**The `main` ruleset was created by hand and is adopted by import.** At the maintainer's instruction the full ruleset
was created by hand as id `28456589`, and `terraform/ruleset.tf` declares it, so its import plans a `no-op`;
`main_ruleset_id` carries the id. It adds the `commit_message_pattern` rule "no co-authored-by trailers", which
rejects a commit whose message matches `(?im)^co-authored-by:`. Repository administrators bypass it always, matching
issue #14 and the `holon-agentic-coder` ruleset; this supersedes the same day's instruction to create it with no bypass
actors.

**`code_quality` is set out of band, and the gate refuses any ruleset update.** The live ruleset carries
`code_quality` at severity `errors`, which provider 6.13.0 cannot declare and drops when it reads the ruleset. Removing
it in GitHub therefore shows no drift, and any planned update of the ruleset sends the whole rule set without it and
deletes it. `terraform/plan_gate.py` rejects every update or deletion of a ruleset, so until the provider can declare
`code_quality`, ruleset changes are made through the API and then mirrored in `terraform/ruleset.tf` until its import
plans a `no-op` again.

**The provider token sits behind the GitHub Environment `repo-config`.** `REPO_CONFIG_TOKEN` is a secret of that
environment, not of the repository, and the environment names the maintainer as required reviewer. `plan` needs the
token as much as `apply`: importing reads `security_and_analysis` and the ruleset through it, and the workflow token
cannot be granted administration. So the one job names the environment, and every run, `plan_only` included, waits for
the maintainer's approval before its first step. Two jobs would not spare a plan-only run that wait, because the plan
needs the same secret; they would add a second approval and a plan file handed between jobs. Approval comes before the
plan is visible, so the order that reads before writing is a `plan_only` run, then a dispatch with `plan_only` cleared.

The environment is a one-time manual step, not managed here: in **Settings → Environments** create `repo-config`, add
the maintainer under **Required reviewers** with **Prevent self-review** off, because the maintainer both dispatches and
approves, and add the environment secret `REPO_CONFIG_TOKEN`: a fine-grained personal access token or a GitHub App
installation token for this repository with **Administration** and **Issues** read/write. A dispatch before that step
creates the environment with no reviewer, and the run fails on the missing secret before planning.

## What the provider cannot reconcile

Decided by: Thomas Han, maintainer, 2026-12-01.

Code scanning uses CodeQL default setup matching `holon-agentic-coder`: configured, languages `actions` and `python`,
query suite `default`, threat model `remote`, standard runners. `integrations/github` 6.13.0 has no resource for
default setup, so `terraform/residual.py` reconciles it through the API from `terraform/code_scanning.json` in the same
run, plan before apply; how is in
[Repository configuration](../../knowledge/repo_config.md#residual-what-the-provider-cannot-reconcile). It needs no
state either: every run reads the live setup and compares.

Secret scanning non-provider patterns, which issue #14 lists in scope, are the same script's second declaration,
`terraform/security_and_analysis.json`. Provider 6.13.0 lists `secret_scanning_non_provider_patterns` in the
`github_repository` schema, but `calculateSecurityAndAnalysis` never sends it and `flattenSecurityAndAnalysis` never
reads it back. Declared in HCL it would never enable, and every empty-state plan, including the one after an apply,
would plan `github_repository.this` as an update, so the gate would never report no drift. `PATCH /repos/{owner}/{repo}`
accepts it under `security_and_analysis`, so the script reconciles it there. GitHub answers `200` to enabling it on this
repository and leaves it `disabled` (issue #17), so the declaration is `disabled`, which still reports drift if it is
switched on by hand; an apply would switch it back off, so if enabling it ever holds, declare `enabled` instead of
approving that apply.

## Evidence

OpenTofu 1.13.10 and `integrations/github` 6.13.0, against this repository and its live `main` ruleset `28456589`, with
only `plan`, `show` and `validate`, measured 2026-12-01:

| Check                                                                  | Result                                                                                                      |
| :--------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------- |
| Empty-state plan of the declaration                                    | `Plan: 6 to import, 0 to add, 2 to change, 0 to destroy`; the ruleset import is a `no-op`                   |
| A second empty-state plan                                              | `resource_changes` identical to the first                                                                   |
| A copy declaring the live values                                       | `Plan: 6 to import, 0 to add, 0 to change, 0 to destroy`, every action `no-op`                              |
| The same copy with `-detailed-exitcode`                                | exit `2`                                                                                                    |
| `main_ruleset_id` empty, as with no `main` ruleset                     | `Plan: 5 to import, 1 to add, 2 to change, 0 to destroy`: the ruleset plans a create                        |
| `main_ruleset_id` set to an id that does not exist                     | import reads `GET .../rulesets/123`, gets `404` and the plan fails; nothing is created                      |
| `main_ruleset_id` set to `1,2`, as with two rulesets named `main`      | the variable validation fails the plan                                                                      |
| The repository block and its `import` deleted, references made literal | `Plan: 5 to import, 0 to add, 1 to change, 0 to destroy`: no destroy                                        |
| The label set's `import` block deleted                                 | the label set plans as a create with `before` null; the gate checks the live list                           |
| Importers read in the provider source                                  | labels, alerts, dependabot and the default branch take the repository name; the ruleset takes `<repo>:<id>` |
| Provider source searched for `secret_scanning_non_provider_patterns`   | a schema entry only: neither sent on apply nor read back                                                    |
| Provider schema searched for code scanning                             | no resource or data source for code scanning or default setup                                               |
| `GET .../code-scanning/default-setup`, both repositories               | `holon-agentic-coder` matches the declaration; this repository reads `not-configured`                       |
| `GET /repos/{owner}/{repo}`, both repositories                         | `secret_scanning_non_provider_patterns` reads `disabled`                                                    |

The acceptance tests on issue #14 (2026-12-01) ran this design against the live repository: seven dispatches from empty
state, covering a clean plan, a manual change detected and restored, two consecutive applies, and an undeclared label
rejected and then deleted when named.

## Alternatives rejected

**A locked remote backend.** It needs a bucket, a lock table and a credential for each, and populated state brings back
the deleted-block hazard that nothing in OpenTofu 1.13.10 can stop.

**State as a workflow artifact, with the restore fixed.** Restoring across runs needs `run-id`, `actions: read` and a
lookup of the last run; artifacts expire and are not locked; and it carries the same deleted-block hazard.

**The ruleset id recorded by hand in a repository variable.** A forgotten recording plans a second create whenever the
ruleset is created again. The lookup removes the step.

## Consequences

Deleting a resource block stops managing the object rather than destroying it. That is silent: nothing in the plan says
an object left the declaration, so review of the diff is the only signal.

Every managed object needs an `import` block. A resource added without one plans a create against an object that may
already exist.

`tofu plan` always reports imports, so its summary line is not a drift signal; the gate's output is. A local `apply`
leaves `terraform/terraform.tfstate` behind, and it has to be removed before the next plan, or that plan is no longer
from empty state.

Each run reads every managed object to import it: a handful of API calls, the cost of adopting by import.

## Triggers to revisit

A second repository, which argues for a module and a locked backend. A ruleset data source in the provider, which
replaces the lookup. A managed resource with no importer. OpenTofu implementing `deletion_protection` on `removed`
blocks, which would make populated state safe. A provider release adding a code scanning default setup resource, which
moves `terraform/code_scanning.json` into HCL. A provider release that sends and reads
`secret_scanning_non_provider_patterns`, which moves `terraform/security_and_analysis.json` back into `repo.tf`. The
script retires when both have moved.
