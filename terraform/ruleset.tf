variable "main_ruleset_id" {
  type    = string
  default = ""

  validation {
    condition     = can(regex("^[0-9]*$", var.main_ruleset_id))
    error_message = "main_ruleset_id is the numeric id of the live main ruleset, or empty before it exists."
  }
}

import {
  for_each = var.main_ruleset_id == "" ? toset([]) : toset([var.main_ruleset_id])
  id       = "local-llm-eval:${each.value}"
  to       = github_repository_ruleset.main
}

resource "github_repository_ruleset" "main" {
  name        = "main"
  repository  = github_repository.this.name
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  bypass_actors {
    actor_id    = "5"
    actor_type  = "RepositoryRole"
    bypass_mode = "always"
  }

  # why: deletion = true enables the branch-deletion rule, which is what protects main. The ruleset API export lists
  # that rule only as {"type": "deletion"}, so a hand translation that looks for a boolean can drop it.
  rules {
    deletion                = true
    non_fast_forward        = true
    required_linear_history = true

    pull_request {
      required_approving_review_count   = 0
      dismiss_stale_reviews_on_push     = false
      require_code_owner_review         = false
      require_last_push_approval        = false
      required_review_thread_resolution = false
      allowed_merge_methods             = ["squash"]
    }

    merge_queue {
      grouping_strategy = "ALLGREEN"
      merge_method      = "SQUASH"
    }

    copilot_code_review {
      review_on_push             = false
      review_draft_pull_requests = false
    }
  }
}
