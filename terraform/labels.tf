locals {
  labels = [
    { name = "benchmark-design", color = "6F42C1", description = "Measurement methodology: suites, comparability, protocol, metrics" },
    { name = "bug", color = "d73a4a", description = "Something isn't working" },
    { name = "documentation", color = "0075ca", description = "Improvements or additions to documentation" },
    { name = "duplicate", color = "cfd3d7", description = "This issue or pull request already exists" },
    { name = "engine-integration", color = "0E8A16", description = "Serving engine adapters: launch, readiness, teardown, telemetry" },
    { name = "enhancement", color = "a2eeef", description = "New feature or request" },
    { name = "epic", color = "5319E4", description = "Umbrella issue that spawns investigation and proof-of-concept stories" },
    { name = "good first issue", color = "7057ff", description = "Good for newcomers" },
    { name = "help wanted", color = "008672", description = "Extra attention is needed" },
    { name = "invalid", color = "e4e669", description = "This doesn't seem right" },
    { name = "needs-decision", color = "B60205", description = "Blocked on a maintainer decision before work can proceed" },
    { name = "project-setup", color = "1D76DB", description = "Repository setup: configuration as code, board, CI, templates" },
    { name = "question", color = "d876e3", description = "Further information is requested" },
    { name = "wontfix", color = "ffffff", description = "This will not be worked on" }
  ]
}

import {
  id = "local-llm-eval"
  to = github_issue_labels.this
}

# why: authoritative, so any live label left out of locals.labels is deleted at apply. All fourteen live labels are
# declared with their live colour and description to keep that deletion empty.
resource "github_issue_labels" "this" {
  repository = github_repository.this.name

  dynamic "label" {
    for_each = local.labels
    content {
      name        = label.value.name
      color       = label.value.color
      description = label.value.description
    }
  }
}
