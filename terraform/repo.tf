import {
  id = "local-llm-eval"
  to = github_repository.this
}

resource "github_repository" "this" {
  name         = "local-llm-eval"
  description  = "Benchmark suite for LLM inference and serving on consumer-grade Apple silicon"
  homepage_url = "https://github.com/Holon-Agentic-Coder/local-llm-eval"

  auto_init          = true
  gitignore_template = "Python"
  default_branch     = "main"
  visibility         = "public"
  has_discussions    = true
  has_issues         = true
  has_wiki           = false
  has_projects       = true
  allow_forking      = true
  archived           = false

  topics = ["apple-silicon", "benchmark", "inference-engines", "kv-cache", "llm"]

  allow_merge_commit = false
  allow_rebase_merge = false
  allow_squash_merge = true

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

    secret_scanning_non_provider_patterns {
      status = "enabled"
    }
  }

  # why: an in-place rename of a live repository is silent and rewrites every past link.
  lifecycle {
    prevent_destroy = true
  }
}

resource "github_repository_vulnerability_alerts" "this" {
  repository = github_repository.this.name
  enabled    = true
}

resource "github_repository_dependabot_security_updates" "this" {
  repository = github_repository.this.name
  enabled    = true
}
