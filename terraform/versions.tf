terraform {
  # why: declarative import blocks arrived in 1.6, and adopting the live repository without recreating it depends on
  # them. The exact CLI version used lives in .terraform-version, which the workflow reads.
  required_version = ">= 1.6.0, < 2.0"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "~> 6.13"
    }
  }
}

provider "github" {
  owner = "Holon-Agentic-Coder"
}
