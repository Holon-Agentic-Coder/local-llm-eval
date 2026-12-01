# Decision 0001: repository configuration is declared in OpenTofu

Decided by: Thomas Han, maintainer. Status: accepted, 2026-11-30. Implements issue #14.

This record holds decisions rather than only architecture notes. Which tool reconciles configuration, what the pipeline
is allowed to write, and who may make it write are all decisions, and each is attributed here. The measurements below
informed them; they did not make them.

## Context

Repository configuration is set by hand in the web UI today: default branch, merge methods, labels, security scanning,
the `main` ruleset. Live values confirm it — `allow_auto_merge`, `delete_branch_on_merge` and `allow_update_branch` are
all `false`, secret scanning and its three sub-settings are all `disabled`, topics are empty, dependabot security
updates are off, and `GET /rulesets` returns an empty list, so `main` has no protection at all. Hand-configured state is
not reviewed, not restorable, and drifts silently.

The requirement that decides the shape: **removing something from the declaration must remove it in GitHub.** A naive
reconciler treats absence as "leave it alone", so a deleted label lives forever.

Two implementations were on the table, and an earlier revision of this repository chose the second one. OpenTofu with
HCL and the `integrations/github` provider, which carries state. Or a committed script over `gh api` that reads the live
repository and writes the difference, keeping no state.

## Decision

**OpenTofu with HCL.** `terraform/` holds the declaration, the plan gate's drift check is the check, and `tofu apply` is
a human command run behind the guards below. State handling is [Decision 0002](0002_throwaway_state.md). How to run it
is in [Repository configuration](../../knowledge/repo_config.md).

The reversal from the scripted design is not a change of taste. It followed from measuring the provider rather than
reading about it, and three findings moved the decision:

1. **Adoption works.** An `import` block adopted the live repository with `Plan: 1 to import, 0 to add, 0 to destroy`.
   Adopting existing objects without recreating them was the objection the scripted design could not answer.
2. **`plan` needs no state at all.** A plan from `import` blocks with no state file present produced
   `Plan: 1 to import, 3 to add, 1 to change, 0 destroy`. Continuous integration therefore needs no backend, which
   removes the single largest cost previously attributed to this option.
3. **A claim that justified the scripted design was false.** It asserted that this organisation returns
   `squash_merge_allowed`, `merge_commit_allowed` and `rebase_merge_allowed` as `null` over REST, which is why merge
   methods were pushed into the `pull_request` rule. Those fields do not exist. The real ones are ordinary booleans and
   read `true`, `true`, `true`. Merge methods are reconcilable as repository settings after all.

Coverage is otherwise complete for `#14`'s scope: settings, topics, the label set through the authoritative
`github_issue_labels`, the ruleset through `github_repository_ruleset`, secret scanning,
`github_repository_dependabot_security_updates` and `github_repository_vulnerability_alerts`.

## Absence and deletion

| Object                          | How absence deletes                                                                  |
| :------------------------------ | :----------------------------------------------------------------------------------- |
| Topics                          | `topics` on `github_repository` is an authoritative list                             |
| Labels                          | `github_issue_labels` is authoritative: it deletes live labels that are not declared |
| Ruleset rules, the ruleset body | the ruleset `PUT` replaces the whole body, so the declared set is authoritative      |
| Settings                        | a fixed set with no notion of removal                                                |

## The guards are part of the decision, not an appendix

Measured on this repository, and each one exists because the naive version of this design does something destructive.

**`github_issue_labels` deletes every undeclared live label at apply time**, unconditionally, inside one resource's
update function, and the plan authorising it reports `0 to destroy`. Declaring only the five labels this project
invented would have deleted GitHub's nine defaults and detached them from the issues carrying them. The guard is
therefore in the declaration: **all fourteen live labels are declared with their live colour and description**, so there
is nothing for the authoritative set to remove.

**A deleted resource block plans a repository deletion.** `prevent_destroy = true` is an in-block lifecycle argument, so
it disappears with the block; with the block removed and state populated, the plan read
`# github_repository.this will be destroyed`. Terraform documents `removed { lifecycle { deletion_protection = true } }`
for this and **OpenTofu 1.13.10 does not implement it**, in either syntax. So `prevent_destroy` stays because it does
stop a replacement. [Decision 0002](0002_throwaway_state.md) keeps state empty, so a deleted block plans no destroy.

**A typo in `name` renames the live repository.** `name` has no `ForceNew`, so a rename plans as `1 to change`.

`terraform/plan_gate.py` is the gate. It reads `tofu show -json` of the saved plan, with the live label list beside it
because a label set planned without its `import` block has no `before` to show a deletion, and rejects any plan that
destroys or replaces `github_repository.*`, changes its `name`, updates or deletes the `main` ruleset, or removes a
label that the run has not explicitly named as prunable, and the workflow refuses to apply when it rejects. It stopped
being advisory when apply moved into the pipeline: with no human reading every plan before it executes, `0 to destroy`
is not a safe signal on this provider and nothing else stands between a merged typo and a write.

## What is not yet covered

`tofu validate` rejects two properties that `#14` requires, and nothing in this repository covers them yet:

| Property                          | Provider response                                                                                                    |
| :-------------------------------- | :------------------------------------------------------------------------------------------------------------------- |
| `secret_scanning_validity_checks` | `Blocks of type "secret_scanning_validity_checks" are not expected here`                                             |
| `code_quality` ruleset rule       | `Blocks of type "code_quality" are not expected here`, though the reference `holon-agentic-coder` ruleset carries it |
| The Projects v2 board             | `ProjectV2` appears 0 times in the provider's source. It is #15's business, not this repository's                    |

## Alternatives rejected

**A stateless reconciler over `gh api`.** Rejected after measurement, having been chosen before it. It covers the two
settings the provider cannot, and its `plan`-exits-non-zero contract is retained by the plan gate's drift exit code.
What decided against it: 350 lines of hand-written comparison code maintained forever, no adoption story for objects
that already exist, drift invisible on any property its author did not think to query — which is exactly how the
merge-method settings were missed for the whole life of that design — and no plan graph, so nothing catches a
destructive write before it happens. Kept in reserve: if the provider is ever abandoned, the migration back is a script
with the same declaration behind it, not a redesign.

**Terraform rather than OpenTofu.** Stronger on one axis, because `deletion_protection` exists there and not here, and
the plan-time gate is its mitigation instead. Rejected on licence: BUSL-1.1 since 1.6 against a repository whose new
files are Apache-2.0, and a Homebrew install path that requires accepting that licence. Revisit if `deletion_protection`
becomes load-bearing enough to outweigh the licence.

**TOML as the declaration format.** Rejected on its own merits: weakest at deeply nested heterogeneous structures, which
is most of a ruleset body. HCL does not have this problem because it was built for these objects.

## Consequences

No state is kept between runs: [Decision 0002](0002_throwaway_state.md) records how every run adopts by import.

A reviewer reading `tofu plan` output is not reading the whole truth on one resource, `github_issue_labels`, which is
why the label set is fully populated and the gate is what stands between a one-word edit and a deleted repository.

The workflow `repo-config` is triggered by hand and runs `plan`, then the gate, then `apply` in one run. It applies no
differently from a laptop, which is what makes the sentence "apply is a human action" still true after this revision:
the pipeline has no other trigger, `plan_only` defaults to `true` so an accidental run changes nothing, the
`repo-config` concurrency group serialises runs, and the plan is written to the run summary before any write happens.
The cost is real and is accepted: `apply` no longer requires reading a plan in a terminal, so a maintainer who
dispatches a run without opening the summary has approved a write they did not read.

The default workflow token cannot be granted administration, so the provider reads `REPO_CONFIG_TOKEN`, a secret of the
GitHub Environment `repo-config`; [Decision 0002](0002_throwaway_state.md#the-main-ruleset-and-the-provider-token)
records it.

## Revisions

| Date       | Decision                                                                                                                  | Decided by |
| :--------- | :------------------------------------------------------------------------------------------------------------------------ | :--------- |
| 2026-11-30 | OpenTofu declares repository configuration; the pipeline runs `plan` only and a human runs `apply`                        | Thomas Han |
| 2026-11-30 | A manually dispatched run performs `plan`, the gate, and `apply`; the gate becomes the enforcement that decision replaces | Thomas Han |
| 2026-12-01 | State handling superseded by decision 0002                                                                                | Thomas Han |
| 2026-12-01 | The hand-created `main` ruleset is adopted, admin bypass kept, updates refused; token behind `repo-config`; see 0002      | Thomas Han |
| 2026-12-01 | CodeQL default setup matches `holon-agentic-coder`, reconciled by a residual script outside the provider; see 0002        | Thomas Han |
| 2026-12-01 | `secret_scanning_validity_checks` is not managed and documented as not working through the provider; see 0004             | Thomas Han |

## Triggers to revisit

A second repository needing this ruleset, which argues for a module and a locked backend. A Projects v2 provider
appearing, which folds #15 into this declaration as re-plumbing rather than a rewrite. Or the provider upstreaming
`secret_scanning_validity_checks` and `code_quality`, which closes the gap that is not yet covered.
