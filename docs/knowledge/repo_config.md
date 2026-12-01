# Repository configuration in OpenTofu

Repository settings, topics, labels, the `main` ruleset and security analysis are declared in `terraform/` and
reconciled by OpenTofu; CodeQL default setup and secret scanning non-provider patterns, which the provider cannot
reconcile, are reconciled by [a residual script](#residual-what-the-provider-cannot-reconcile). The decision behind it,
the people who made it, and the options rejected are in
[project_config decision 0001](../decisions/project_config/0001_opentofu_repository_configuration.md); state handling is
in [project_config decision 0002](../decisions/project_config/0002_throwaway_state.md).

## Layout

| Path                                   | What it holds                                                                                                         |
| :------------------------------------- | :-------------------------------------------------------------------------------------------------------------------- |
| `terraform/versions.tf`                | Version constraints and the `integrations/github` provider                                                            |
| `terraform/repo.tf`                    | Repository settings, topics, merge methods, `security_and_analysis`, vulnerability alerts, dependabot, default branch |
| `terraform/labels.tf`                  | The authoritative label set                                                                                           |
| `terraform/ruleset.tf`                 | The `main` branch ruleset                                                                                             |
| `terraform/plan_gate.py`               | Rejects a plan that would destroy, replace, rename, or silently delete                                                |
| `terraform/code_scanning.json`         | The declared CodeQL default setup                                                                                     |
| `terraform/security_and_analysis.json` | The declared `security_and_analysis` fields the provider never sends                                                  |
| `terraform/residual.py`                | Reconciles those two declarations through the API: plan reports drift, apply writes it                                |
| `.terraform-version`                   | The one OpenTofu version this repository is maintained against                                                        |
| `.github/workflows/repo-config.yml`    | Manually dispatched build: plan, gate, residual plan, apply, residual apply                                           |
| `.github/dependabot.yml`               | Grouped Dependabot security updates; version updates are off (`open-pull-requests-limit: 0`)                          |
| `LICENSE`                              | Apache-2.0                                                                                                            |

## Commands

```bash
brew install opentofu                 # or verify the release archive against its SHA256SUMS
tofu -chdir=terraform fmt
tofu -chdir=terraform init -input=false -lockfile=readonly
tofu -chdir=terraform validate
rm -f terraform/terraform.tfstate terraform/terraform.tfstate.backup
set -o pipefail
main_ruleset_id="$(gh api --paginate repos/Holon-Agentic-Coder/local-llm-eval/rulesets \
  --jq '.[] | select(.source_type == "Repository" and .name == "main") | .id' | paste -sd, -)"
export TF_VAR_main_ruleset_id="${main_ruleset_id:?no main ruleset id: stop here, do not plan}"
tofu -chdir=terraform plan -out=plan.tfplan
tofu -chdir=terraform show -json plan.tfplan > terraform/plan.json
gh api --paginate repos/Holon-Agentic-Coder/local-llm-eval/labels --jq '.[].name' > terraform/live_labels.txt
python3 terraform/plan_gate.py terraform/plan.json terraform/live_labels.txt  # 0 no drift, 2 drift, 1 rejected
tofu -chdir=terraform apply plan.tfplan
GITHUB_REPOSITORY=Holon-Agentic-Coder/local-llm-eval python3 terraform/residual.py plan  # 0 no drift, 2 drift, 1 failed
GITHUB_REPOSITORY=Holon-Agentic-Coder/local-llm-eval python3 terraform/residual.py apply
```

Every plan starts from empty state and adopts by import, so its summary always lists imports and its exit code is not a
drift signal; the gate's exit code is. Plan only after the `export` line succeeds: an empty or unset
`TF_VAR_main_ruleset_id` plans the `main` ruleset as a create, the gate passes a create, and `apply` would add a second
ruleset without the out-of-band `code_quality` rule. Why, and what that costs, is in
[project_config decision 0002](../decisions/project_config/0002_throwaway_state.md).

Applying is dispatched by hand from the **Actions** tab, run `repo-config`. It plans, runs the gate, and then applies in
the same run, which is a maintainer decision recorded in
[project_config decision 0001](../decisions/project_config/0001_opentofu_repository_configuration.md). `plan_only`
defaults to `true`, so a run started by accident reports and changes nothing; clearing it is the act of approval. The
plan lands in the run summary, and reading it is still the reviewer's job — the gate stops the catastrophic cases, not
the merely wrong ones. A run that finds drift still finishes green: the drift shows as `drift: true` or
`residual_drift: true` and in the summary, not as a failed run. Only a gate rejection or a failed read turns a run red.

The provider token is the secret `REPO_CONFIG_TOKEN` of the GitHub Environment `repo-config`, so every run, plan-only
included, waits for the maintainer's approval. Setting the environment up is a one-time manual step; it, the token's
permissions and the reasons are in
[project_config decision 0002](../decisions/project_config/0002_throwaway_state.md#the-main-ruleset-and-the-provider-token).
The workflow's own `GITHUB_TOKEN` only reads the `main` ruleset id and the live label list. A run without the secret
fails before planning.

## Residual: what the provider cannot reconcile

`terraform/residual.py` reconciles, outside OpenTofu, the two settings provider 6.13.0 cannot: code scanning default
setup, which has no resource or data source, and `security_and_analysis.secret_scanning_non_provider_patterns`, which
`github_repository` accepts in its schema but neither sends on apply nor reads back, so declared in HCL it never enables
and plans an update on every run. Why, and when each moves into HCL, is in
[project_config decision 0002](../decisions/project_config/0002_throwaway_state.md#what-the-provider-cannot-reconcile).
The `code_quality` ruleset rule is not the script's: it stays guarded by the plan gate until a provider release resolves
[integrations/terraform-provider-github#3664](https://github.com/integrations/terraform-provider-github/issues/3664).

The declaration is `terraform/code_scanning.json`, the one place it is kept: `state`, `languages`, `query_suite`,
`threat_model` and `runner_type`, the fields `PATCH /repos/{owner}/{repo}/code-scanning/default-setup` accepts that
`holon-agentic-coder` sets. `schedule` is not declared because the endpoint does not accept it; GitHub sets it to
`weekly` once default setup is configured. The script reads the endpoint with `gh api`, compares each declared field
(`languages` ignoring order), and prints every difference. `plan`, the default, never writes and exits `0` without
drift, `2` with drift and `1` when the read fails. `apply` reads again and sends the declaration as one `PATCH` only
when something differs. Both need **Administration** on the token: read for `plan`, write for `apply`.

The second declaration is `terraform/security_and_analysis.json`, the one place it is kept. It declares
`secret_scanning_non_provider_patterns` `disabled`, the only state GitHub holds here: a `PATCH` enabling it returns
`200` and reads back `disabled` (issue #17). Declaring it rather than dropping it keeps the residual plan reporting
drift if it is ever switched on by hand. An apply would switch it back off, so if enabling it ever holds, declare
`enabled` instead of approving that apply. Each field is compared with the same field of `security_and_analysis` in
`GET /repos/{owner}/{repo}`, and `apply` sends the declaration as `PATCH /repos/{owner}/{repo}` with only
`security_and_analysis` in the body. A token without **Administration** read gets no `security_and_analysis` in that
response, and the script fails rather than reporting drift. The residual apply runs after `tofu apply`, which enables
`secret_scanning` first.

The script exits with the worst of the two results. `terraform/tests/test_residual.py` runs it against `GET` responses
recorded from both repositories, with the same `uvx pytest` command as the gate's tests.

In the workflow the residual plan runs after the plan gate, with `REPO_CONFIG_TOKEN` as `GH_TOKEN`, on every run. The
two drift signals are independent: `tofu apply` runs on the gate's drift and the residual apply on the residual plan's,
each only with `plan_only` cleared, in that order. A gate rejection or a failed residual read fails the run before
either apply, so nothing is written.

## Which version is pinned where

| Layer            | Where it is pinned                                                     | Why there                                                                                                                                                                                                                                                           |
| :--------------- | :--------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| OpenTofu CLI     | `.terraform-version`, read by the workflow through `tofu_version_file` | One file holds the version instead of three places agreeing by luck. `required_version` in `versions.tf` is a compatibility contract, not that pin: its `1.6` floor exists because declarative `import` blocks arrived in 1.6, and below it adoption does not exist |
| Provider         | `.terraform.lock.hcl`, currently `6.13.0` with hashes                  | `~> 6.13` states what is acceptable; the lock states what was used and verified, and `tofu init` honours it unless told to upgrade. Reproducibility belongs in the lock, which is why it is committed                                                               |
| Workflow actions | `@v4`, `@v1` major tags                                                | Standard pinning for third-party actions; a digest pin is available later if the repository starts caring about supply-chain replay                                                                                                                                 |

## Adoption

Every managed object carries an `import` block, so existing objects are adopted rather than recreated; the import ids
and the `main` ruleset lookup are listed in
[project_config decision 0002](../decisions/project_config/0002_throwaway_state.md).

## Guards, and the hazards they answer

These are not style rules. Each one exists because the naive version of this configuration does something destructive.

**Declare every live label.** `github_issue_labels` is authoritative: it deletes live labels absent from the
declaration, and it does so inside one resource's update function without the plan saying `1 to destroy`. All fourteen
live labels are declared with their live colour and description, so the deletion set is empty. The label set is
imported, so a label missing from the declaration shows in its `before`; the gate also compares the declaration against
the live label list, which still catches it if the label set is ever planned as a create without its import. Adding a
label to GitHub through the web UI without adding it here is how a label gets detached from the issues carrying it.

**Do not delete or rename `github_repository.this`.** `prevent_destroy = true` stops a replacement, and an edit to
`name` plans as an in-place change rather than an error. It does not stop a deletion: with the block removed and state
populated, the plan reads `github_repository.this will be destroyed`, because that lifecycle flag lives inside the block
it deletes. Terraform's `removed { lifecycle { deletion_protection = true } }` guard for exactly this case is not
implemented in OpenTofu 1.13.10. No run carries state, so today a removed block plans no destroy and the repository
silently stops being managed.

**The plan gate is what makes automated apply survivable.** `terraform/plan_gate.py` reads the `tofu show -json`
document of the saved plan and a file of live label names, one per line, which the workflow fetches with a read-only
`gh api --paginate repos/{owner}/{repo}/labels`. It refuses the run when the plan would destroy or replace
`github_repository.*`, change its `name`, update or delete a ruleset, or drop a live or prior label that the dispatch
did not name in `allow_label_deletions`. A ruleset update is refused because it would delete the live `code_quality`
rule, so ruleset changes go through the API for now; see
[project_config decision 0002](../decisions/project_config/0002_throwaway_state.md#the-main-ruleset-and-the-provider-token).
It fails closed: an unreadable plan, a document with no `resource_changes`, or a label-set write with no live label list
is a rejection. A passing plan exits `0` when every resource change is a `no-op` and `2` when anything else is planned,
listing each drifted address. The workflow runs it between plan and apply, applies only on `2`, and a rejected plan
never reaches GitHub.

`terraform/tests/` checks the gate against real `tofu show -json` output captured from empty-state plans of this
configuration (the declaration, a copy declaring the live values so every import is a `no-op`, a rename, a
`-replace=github_repository.this` with `prevent_destroy` lifted, a removed `wontfix` label, the label set without its
import, a changed ruleset parameter) and the live label list read at the same time:

```bash
uvx pytest -q terraform/tests -p no:cacheprovider
```

Regenerate a fixture with `tofu plan -out=plan.tfplan` and `tofu show -json plan.tfplan` in a copy of `terraform/`
carrying the edit, never by hand, so its shape cannot drift from what the workflow feeds the gate. A repository destroy
has no fixture because no empty-state plan can produce one: with nothing in state, `tofu plan -destroy` plans no
changes.

**Read the provider schema, not the documentation and not an API export.** Writing this configuration produced four
errors that `tofu validate` caught and the reference documentation did not predict:

| Assumed                                                 | Provider reality                                                              |
| :------------------------------------------------------ | :---------------------------------------------------------------------------- |
| `github_repository_security_and_analysis` is a resource | `security_and_analysis` is a block inside `github_repository`                 |
| `git_ignore_template`                                   | `gitignore_template`                                                          |
| `private_issues_enabled`                                | no such argument                                                              |
| A ruleset written from `GET /repos/{repo}/rulesets`     | `rules { }` with different names, and a boolean where the export lists a type |

That last one is the dangerous case. The export lists an enabled rule only by its type, so branch-deletion protection
reads `{"type": "deletion"}` with no boolean; the provider spells the same rule `deletion = true`. A hand translation
that looks for a boolean finds none and leaves `main` deletable while reading as protected.

## Coverage

| Scope                                                                                                                                                                | Status                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| :------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Settings, topics, merge methods and commit message templates, default branch, labels, ruleset, secret scanning and push protection, dependabot, vulnerability alerts | Declared here                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| CodeQL default setup                                                                                                                                                 | Declared in `terraform/code_scanning.json`, reconciled by `residual.py`                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `secret_scanning_non_provider_patterns`                                                                                                                              | Declared `disabled` in `terraform/security_and_analysis.json`, reconciled by `residual.py`: GitHub answers `200` to enabling it on this repository and leaves it `disabled` (issue #17), and holon-agentic-coder has it disabled                                                                                                                                                                                                                                                                                  |
| `secret_scanning_validity_checks`                                                                                                                                    | **Not managed, does not work through the provider**: `tofu validate` rejects the block, and nothing in this repository declares or compares it, so a change in the UI shows no drift. Live value `disabled`, as in holon-agentic-coder. See [project_config decision 0004](../decisions/project_config/0004_validity_checks_not_managed.md)                                                                                                                                                                       |
| `code_quality` ruleset rule                                                                                                                                          | **Waiting on upstream**: provider 6.13.0 has no `code_quality` block and drops the rule when it reads the ruleset. It is set on the live ruleset through the API, and the plan gate refuses every ruleset update so an apply cannot delete it. Support is requested in [integrations/terraform-provider-github#3664](https://github.com/integrations/terraform-provider-github/issues/3664); once a release resolves it, declare `code_quality` in `terraform/ruleset.tf` and lift the gate's refusal (issue #22) |
| Grouped security updates                                                                                                                                             | Declared in `.github/dependabot.yml`: one group per ecosystem with `applies-to: security-updates`; the repository toggle has no API                                                                                                                                                                                                                                                                                                                                                                               |
| Dependency graph                                                                                                                                                     | Set in **Settings → Advanced Security** by hand: no per-repository API. `PUT .../vulnerability-alerts` returned 204 while `GET .../dependency-graph/sbom` returned 404 until it was switched on there                                                                                                                                                                                                                                                                                                             |
| Dependabot malware alerts                                                                                                                                            | Set in **Settings → Advanced Security** by hand: no REST endpoint, `security_and_analysis` key or code security configuration field                                                                                                                                                                                                                                                                                                                                                                               |
| The Projects v2 board                                                                                                                                                | Declared in `board/board.json`, reconciled by `board/reconcile.py`; see [Board configuration](board_config.md)                                                                                                                                                                                                                                                                                                                                                                                                    |
| Archive/unarchive                                                                                                                                                    | `archived = false` is declared, so an archived repository plans an update and `apply` unarchives it; `archive_on_destroy` is not used                                                                                                                                                                                                                                                                                                                                                                             |

## Verified

The declaration was tested against the live repository on 2026-12-01; the runs and their results are on issue #14.

| Check                                     | Result                                                                                         |
| :---------------------------------------- | :--------------------------------------------------------------------------------------------- |
| Plan on an unchanged repository           | No drift from OpenTofu or `residual.py`                                                        |
| A setting changed outside the declaration | The plan names it and the gate reports drift                                                   |
| `apply` twice                             | The first writes, the second skips both apply steps                                            |
| A label created by hand                   | The gate rejects the plan unless `allow_label_deletions` names it, and then `apply` deletes it |

## State

None is kept between runs; see [project_config decision 0002](../decisions/project_config/0002_throwaway_state.md).
