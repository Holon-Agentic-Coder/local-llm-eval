# Repository configuration in OpenTofu

Repository settings, topics, labels, the `main` ruleset and security analysis are declared in `terraform/` and
reconciled by OpenTofu. The decision behind it, the people who made it, and the options rejected are in
[Decision 0001](../decisions/repo_config/0001-opentofu-repository-configuration.md).

## Layout

| Path                                | What it holds                                                                                         |
| :---------------------------------- | :---------------------------------------------------------------------------------------------------- |
| `terraform/versions.tf`             | Version constraints and the `integrations/github` provider                                            |
| `terraform/repo.tf`                 | Repository settings, topics, merge methods, `security_and_analysis`, vulnerability alerts, dependabot |
| `terraform/labels.tf`               | The authoritative label set                                                                           |
| `terraform/ruleset.tf`              | The `main` branch ruleset                                                                             |
| `terraform/plan_gate.py`            | Rejects a plan that would destroy, replace, rename, or silently delete                                |
| `.terraform-version`                | The one OpenTofu version this repository is maintained against                                        |
| `.github/workflows/repo-config.yml` | Manually dispatched build: plan, gate, apply                                                          |
| `LICENSE`                           | Apache-2.0                                                                                            |

## Commands

```bash
brew install opentofu                 # or verify the release archive against its SHA256SUMS
tofu -chdir=terraform fmt
tofu -chdir=terraform validate
tofu -chdir=terraform plan            # exit 0 nothing to do, exit 2 changes pending, exit 1 error
tofu -chdir=terraform apply plan.tfplan
```

`plan` exits `2` when GitHub differs from the declaration, which is the whole drift check: no parsing, no backend, no
credentials beyond read access.

Applying is dispatched by hand from the **Actions** tab, run `repo-config`. It plans, runs the gate, and then applies in
the same run, which is a maintainer decision recorded in Decision 0001. `plan_only` defaults to `true`, so a run started
by accident reports and changes nothing; clearing it is the act of approval. The plan lands in the run summary, and
reading it is still the reviewer's job — the gate stops the catastrophic cases, not the merely wrong ones.

## Which version is pinned where

| Layer            | Where it is pinned                                                     | Why there                                                                                                                                                                                                                                                           |
| :--------------- | :--------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| OpenTofu CLI     | `.terraform-version`, read by the workflow through `tofu_version_file` | One file holds the version instead of three places agreeing by luck. `required_version` in `versions.tf` is a compatibility contract, not that pin: its `1.6` floor exists because declarative `import` blocks arrived in 1.6, and below it adoption does not exist |
| Provider         | `.terraform.lock.hcl`, currently `6.13.0` with hashes                  | `~> 6.13` states what is acceptable; the lock states what was used and verified, and `tofu init` honours it unless told to upgrade. Reproducibility belongs in the lock, which is why it is committed                                                               |
| Workflow actions | `@v4`, `@v1` major tags                                                | Standard pinning for third-party actions; a digest pin is available later if the repository starts caring about supply-chain replay                                                                                                                                 |

## Adoption

`terraform/repo.tf` carries an `import` block for the live repository, so the existing repository is adopted rather than
recreated. Adoption needs no prior state: a plan with no state file present reports
`Plan: 1 to import, 4 to add, 1 to change, 0 to destroy`. Losing state costs one re-import, which is why local state is
acceptable for now.

## Guards, and the hazards they answer

These are not style rules. Each one exists because the naive version of this configuration does something destructive.

**Declare every live label.** `github_issue_labels` is authoritative: it deletes live labels absent from the
declaration, and it does so inside one resource's update function without the plan saying `1 to destroy`. All fourteen
live labels are declared with their live colour and description, so the deletion set is empty. Because there is no state
yet, the current plan cannot demonstrate this; the safety rests on the declaration being complete. Adding a label to
GitHub through the web UI without adding it here is how a label gets detached from the issues carrying it.

**Do not delete or rename `github_repository.this`.** `prevent_destroy = true` stops a replacement, and an edit to
`name` plans as an in-place change rather than an error. It does not stop a deletion: with the block removed and state
populated, the plan reads `github_repository.this will be destroyed`, because that lifecycle flag lives inside the block
it deletes. Terraform's `removed { lifecycle { deletion_protection = true } }` guard for exactly this case is not
implemented in OpenTofu 1.13.10.

**The plan gate is what makes automated apply survivable.** `terraform/plan_gate.py` reads `tofu show -json plan.tfplan`
and refuses the run when it would destroy or replace `github_repository.*`, change its `name`, delete a ruleset, or drop
a label that the dispatch did not name in `allow_label_deletions`. The workflow runs it between plan and apply, so a
rejected plan never reaches GitHub.

**Read the provider schema, not the documentation and not an API export.** Writing this configuration produced four
errors that `tofu validate` caught and the reference documentation did not predict:

| Assumed                                                 | Provider reality                                              |
| :------------------------------------------------------ | :------------------------------------------------------------ |
| `github_repository_security_and_analysis` is a resource | `security_and_analysis` is a block inside `github_repository` |
| `git_ignore_template`                                   | `gitignore_template`                                          |
| `private_issues_enabled`                                | no such argument                                              |
| A ruleset written from `GET /repos/{repo}/rulesets`     | `rules { }` with different rule names and inverted booleans   |

That last one is the dangerous case. The export spells branch protection as `deletion: false` inside `branch_rule`,
meaning deletion is permitted; the provider spells the same rule `deletion = true`, meaning the deletion rule is
enabled. A hand translation of an export would have left `main` deletable while reading as protected.

## Coverage

| Scope                                                                                                                   | Status                                                                     |
| :---------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------- |
| Settings, topics, merge methods, labels, ruleset, secret scanning and push protection, dependabot, vulnerability alerts | Declared here                                                              |
| `secret_scanning_validity_checks`                                                                                       | Not expressible: no such block in the provider schema                      |
| `code_quality` ruleset rule                                                                                             | Not expressible: no such block in the provider schema                      |
| The Projects v2 board                                                                                                   | Out of scope, see issue #15                                                |
| Archive/unarchive                                                                                                       | Never reconciled: destroying repository state is not the same as archiving |

## State

State is local for now, promoted to a shared store when a second machine needs it and to a locked remote backend only
when a second repository arrives. Nothing credential-shaped may live in state; today it holds repository metadata, label
names and ruleset ids.
