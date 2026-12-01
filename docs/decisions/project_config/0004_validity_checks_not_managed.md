# Decision 0004: secret scanning validity checks are not managed

Decided by: Thomas Han, maintainer, in issue #22. Status: accepted, 2026-12-01. Amends decision 0001.

## Context

[Decision 0001](0001_opentofu_repository_configuration.md) lists `secret_scanning_validity_checks` as not yet covered:
`tofu validate` rejects it with `Blocks of type "secret_scanning_validity_checks" are not expected here` on
`integrations/github` 6.13.0, the latest release. On 2026-12-01 the provider had no upstream issue for the
repository-level setting
([integrations/terraform-provider-github#3390](https://github.com/integrations/terraform-provider-github/issues/3390)
asks only for the organization-level one), and since 2026-11-25 it accepts pull requests only from collaborators with
write access, so this repository cannot contribute the fix. The live value is `disabled`, as it is in
`holon-agentic-coder`.

## Decision

**Validity checks are not managed, and the docs record that they do not work through the provider** (maintainer). No
declaration, script or test data in this repository names the setting: OpenTofu cannot express it, and `residual.py`
does not reconcile it.

## Alternatives rejected

**Reconciling it in `residual.py`**, as `secret_scanning_non_provider_patterns` is. It would close the gap without the
provider. Not pursued: the maintainer ruled in issue #22 that it will not be reconciled here.

**Reporting it upstream.** Not pursued; the maintainer follows the `code_quality` request in
[integrations/terraform-provider-github#3664](https://github.com/integrations/terraform-provider-github/issues/3664)
instead.

## Consequences

A change to validity checks in the web UI is invisible to every plan here: nothing declares or compares the setting, so
nothing reports drift on it. Decision 0001's "not yet covered" list keeps its entry, and this record changes its status
from "not yet covered" to "not managed". The coverage status is kept in
[Repository configuration](../../knowledge/repo_config.md#coverage).

## Triggers to revisit

A provider release that accepts `secret_scanning_validity_checks` in `security_and_analysis`.
