# GitHub Actions deploys with OIDC (ADR-006): no stored AWS keys. Only jobs of this repository
# that run in the dev environment may assume the role, and the role may only push images, move
# functions, run migrations and publish the web (runbook section 1).
# A job that names an environment gets a token whose subject names the environment, not the
# branch, so the trust below cannot check the branch itself. The branch is enforced by the dev
# environment's deployment branch rule on GitHub, which allows main only (set 22-12-2026, #458);
# keep that rule, or any branch given the dev environment could assume this role.
# The repository uses GitHub's immutable subject (owner and repository ids next to the names),
# read from repos/<owner>/<name>/actions/oidc/customization/sub; ids are public. The trust also
# keeps the name-only form, so it holds if that setting is switched back.
variable "github_subject_prefix" {
  description = "sub_claim_prefix of the repository's OIDC subject (immutable form)."
  type        = string
  default     = "repo:GetAudits@370551548/getaudits@1501508358"
}

variable "github_repository" {
  description = "owner/name of the repository whose workflows deploy."
  type        = string
  default     = "GetAudits/getaudits"
}

variable "create_github_oidc_provider" {
  description = "Create the GitHub OIDC provider. An account holds one per URL, so leave false where one already exists (it must list sts.amazonaws.com); this configuration then only reads it."
  type        = bool
  default     = false
}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_github_oidc_provider ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 0 : 1
  url   = "https://token.actions.githubusercontent.com"
}

locals {
  github_oidc_provider_arn = var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
}

data "aws_iam_policy_document" "github_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${var.github_repository}:environment:dev",
        "${var.github_subject_prefix}:environment:dev",
      ]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name                 = "${local.name}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.github_assume.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy" "github_deploy" {
  name = "deploy"
  role = aws_iam_role.github_deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:DescribeImages"]
        Resource = [for r in aws_ecr_repository.service : r.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["lambda:UpdateFunctionCode", "lambda:GetFunction", "lambda:GetFunctionConfiguration", "lambda:InvokeFunction"]
        Resource = "${local.arn_prefix}:lambda:${var.region}:${local.account}:function:${local.name}-*"
      },
      { Effect = "Allow", Action = "lambda:ListFunctions", Resource = "*" },
      { Effect = "Allow", Action = ["s3:PutObject", "s3:GetObject", "s3:ListBucket"], Resource = [aws_s3_bucket.web.arn, "${aws_s3_bucket.web.arn}/*"] },
      { Effect = "Allow", Action = "cloudfront:CreateInvalidation", Resource = aws_cloudfront_distribution.web.arn },
    ]
  })
}

output "github_deploy_role_arn" {
  description = "Set as the repository variable AWS_DEPLOY_ROLE_ARN."
  value       = aws_iam_role.github_deploy.arn
}
