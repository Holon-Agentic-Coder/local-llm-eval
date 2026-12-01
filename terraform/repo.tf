import {
  id = "local-llm-eval"
  to = github_repository.this
}

resource "github_repository" "this" {
  name         = "local-llm-eval"
  description  = "Benchmark suite for LLM inference and serving on consumer-grade Apple silicon"
  homepage_url = "https://github.com/Holon-Agentic-Coder/local-llm-eval"

  visibility      = "public"
  has_discussions = false
  has_issues      = true
  has_wiki        = false
  has_projects    = true
  allow_forking   = true
  archived        = false

  topics = ["apple-silicon", "benchmark", "inference-engines", "kv-cache", "llm"]

  allow_merge_commit = false
  allow_rebase_merge = false
  allow_squash_merge = true

  squash_merge_commit_title   = "COMMIT_OR_PR_TITLE"
  squash_merge_commit_message = "COMMIT_MESSAGES"
  merge_commit_title          = "MERGE_MESSAGE"
  merge_commit_message        = "PR_TITLE"

  allow_auto_merge       = true
  delete_branch_on_merge = true
  allow_update_branch    = true

  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }

    secret_scanning_push_protection {
      status = "enabled"
    }
  }

  # why: blocks a replacement. Removing this block plans no destroy at all, because every run starts from empty state.
  lifecycle {
    prevent_destroy = true
  }
}

import {
  id = "local-llm-eval"
  to = github_repository_vulnerability_alerts.this
}

resource "github_repository_vulnerability_alerts" "this" {
  repository = github_repository.this.name
  enabled    = true
}

import {
  id = "local-llm-eval"
  to = github_repository_dependabot_security_updates.this
}

resource "github_repository_dependabot_security_updates" "this" {
  repository = github_repository.this.name
  enabled    = true
}

import {
  id = "local-llm-eval"
  to = github_branch_default.this
}

resource "github_branch_default" "this" {
  repository = github_repository.this.name
  branch     = "main"
}
