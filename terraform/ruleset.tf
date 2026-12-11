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
    actor_id    = 5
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

    commit_message_pattern {
      name     = "no co-authored-by trailers"
      operator = "regex"
      pattern  = "(?im)^co-authored-by:"
      negate   = true
    }

    merge_queue {
      check_response_timeout_minutes    = 60
      grouping_strategy                 = "ALLGREEN"
      max_entries_to_build              = 5
      max_entries_to_merge              = 5
      merge_method                      = "SQUASH"
      min_entries_to_merge              = 1
      min_entries_to_merge_wait_minutes = 5
    }

    copilot_code_review {
      review_on_push             = false
      review_draft_pull_requests = false
    }

    required_status_checks {
      strict_required_status_checks_policy = false
      do_not_enforce_on_create             = false

      required_check {
        context        = "hygiene"
        integration_id = 15368
      }

      required_check {
        context        = "test (macos)"
        integration_id = 15368
      }
    }
  }
}
