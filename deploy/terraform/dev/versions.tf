# Terraform for the GetAudits dev stage (ADR-006). Applied only through cd/tf-dev.sh.
# State stays on the product owner's machine until a shared backend is chosen (feature 013 plan).
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 6.0" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
    archive = { source = "hashicorp/archive", version = "~> 2.7" }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { project = "getaudits", stage = var.stage, managed_by = "terraform" }
  }
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}
data "aws_availability_zones" "available" { state = "available" }

locals {
  name     = "getaudits-${var.stage}"
  account  = data.aws_caller_identity.current.account_id
  services = ["platform", "forms", "schedules", "audits", "actions", "reports", "notifications", "analytics", "workflows", "media", "copilot"]
}
