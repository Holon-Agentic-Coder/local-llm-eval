# Decision 0002: OpenTofu runs with throwaway state

Decided by: Thomas Han, maintainer. Status: accepted, 2026-12-01. Implements issue #17, guard 3. Amends decision 0001.

## Context

[Decision 0001](0001-opentofu-repository-configuration.md) kept state as the workflow artifact `terraform-state`. The
restore step called `actions/download-artifact@v4` without `run-id` or `github-token`, so it only saw artifacts from
the current run and `continue-on-error` hid the miss: every run already planned from empty state. Two hazards depend on
state being populated. A deleted `github_repository` block plans a repository deletion, because `prevent_destroy` lives
in the block it deletes and OpenTofu 1.13.10 has no `removed { lifecycle { deletion_protection = true } }`. And with
`import` blocks present, `tofu plan -detailed-exitcode` exits `2` whenever an import is pending, so it cannot signal
drift.

## Decision

**No persistent state, no backend, no artifact.** Every run plans from empty state and adopts every managed object
through an `import` block:

| Resource                                             | Import id                                             |
| :--------------------------------------------------- | :---------------------------------------------------- |
| `github_repository.this`                             | `local-llm-eval`                                      |
| `github_issue_labels.this`                           | `local-llm-eval`                                      |
| `github_repository_vulnerability_alerts.this`        | `local-llm-eval`                                      |
| `github_repository_dependabot_security_updates.this` | `local-llm-eval`                                      |
| `github_repository_ruleset.main`                     | `local-llm-eval:<numeric id>`, from `main_ruleset_id` |

The ruleset id exists only after the first apply creates it, and `integrations/github` 6.13.0 has no ruleset data
source. The variable `main_ruleset_id` is empty until then, which leaves the import out and plans a create. The workflow
fills it on every run from a read-only lookup of the repository ruleset named `main`, so no id is recorded by hand.

Drift is read from `tofu show -json` of the saved plan, not from the exit code: any `resource_changes` entry whose
`change.actions` is not `["no-op"]` is drift, and an import that changes nothing is not. `terraform/plan_gate.py`
reports it as exit `2`, and the workflow applies only on that exit with `plan_only` cleared.

## Evidence

OpenTofu 1.13.10 and `integrations/github` 6.13.0, against this repository, with only `plan`, `show` and `validate`:

| Check                                                                  | Result                                                                                  |
| :--------------------------------------------------------------------- | :-------------------------------------------------------------------------------------- |
| Empty-state plan of the declaration                                    | `Plan: 4 to import, 1 to add, 2 to change, 0 to destroy`                                |
| A second empty-state plan                                              | `resource_changes` identical to the first                                               |
| A copy declaring the live values                                       | `Plan: 4 to import, 0 to add, 0 to change, 0 to destroy`, every action `no-op`          |
| The same copy with `-detailed-exitcode`                                | exit `2`                                                                                |
| `main_ruleset_id` set to an id that does not exist                     | import reads `GET .../rulesets/123`, gets `404` and the plan fails; nothing is created  |
| The repository block and its `import` deleted, references made literal | `Plan: 3 to import, 1 to add, 1 to change, 0 to destroy`: no destroy                    |
| The label set's `import` block deleted                                 | the label set plans as a create with `before` null; the gate checks the live list       |
| Importers read in the provider source                                  | labels, alerts and dependabot take the repository name; the ruleset takes `<repo>:<id>` |

## Alternatives rejected

**A locked remote backend.** It needs a bucket, a lock table and a credential for each, and populated state brings back
the deleted-block hazard that nothing in OpenTofu 1.13.10 can stop.

**State as a workflow artifact, with the restore fixed.** Restoring across runs needs `run-id`, `actions: read` and a
lookup of the last run; artifacts expire and are not locked; and it carries the same deleted-block hazard.

**The ruleset id recorded by hand in a repository variable.** A forgotten recording plans a second create after the
first apply. The lookup removes the step.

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
blocks, which would make populated state safe.
