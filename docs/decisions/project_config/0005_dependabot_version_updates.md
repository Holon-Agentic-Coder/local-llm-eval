# Decision 0005: Dependabot opens version updates for github-actions and uv, grouped weekly

Decided by: Thomas Han, maintainer. Status: accepted, 2026-12-11. Implements issue #40.

## Context

Since #19, `.github/dependabot.yml` covered `github-actions` only, with `open-pull-requests-limit: 0`, so Dependabot
opened security updates but never version updates. Since #27 the repository also has a `uv.lock` that Dependabot did not
cover at all, which #40 records. No Dependabot pull request had ever been opened.

## Decision

**Dependabot version updates are on** (maintainer, 2026-12-11). Both ecosystems, `github-actions` and `uv` (added while
implementing, as #40 asks), are checked weekly. Each ecosystem has one group for version updates and one for security
updates, covering every dependency, so a week produces at most one pull request of each kind per ecosystem. The weekly
interval and the grouping were chosen while implementing.

The working rule is kept in [docs/knowledge/repo_config.md](../../knowledge/repo_config.md); this record keeps the
reasons.

## Alternatives rejected

**Security updates only, as before.** Dependencies drift until a vulnerability forces a large jump at the worst time.

**One pull request per dependency.** Every bump runs the macOS test leg, and hosted macOS runners are scarce
([conventions decision 0002](../conventions/0002_tests_on_macos_only.md)); grouping keeps it to one run per ecosystem
per week.

**A daily interval.** More pull requests for a repository with few dependencies, and no benefit that a weekly batch does
not give.

## Consequences

Dependabot pull requests have to pass the required checks `hygiene` and `test (macos)` and the merge queue like any
other. Inference engines are not covered: most are not distributed through an ecosystem Dependabot reads, and tracking
them is a separate issue.

## Triggers to revisit

Grouped pull requests regularly fail on one dependency and block the rest, or the dependency count grows enough that
per-ecosystem groups become too large to review.
