# One image repository per service, kept when the stage is removed (as the CDK base stack).
resource "aws_ecr_repository" "service" {
  for_each             = toset(local.services)
  name                 = "${local.name}-${each.key}"
  image_tag_mutability = "MUTABLE"
  image_scanning_configuration { scan_on_push = true }
  lifecycle { prevent_destroy = true }
}

resource "aws_ecr_lifecycle_policy" "service" {
  for_each   = aws_ecr_repository.service
  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "keep the newest 20 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 20 }
      action       = { type = "expire" }
    }]
  })
}

# The first dev deploy (CDK, 21-12-2026) failed and kept its empty repositories; Terraform takes
# them over instead of recreating them. Harmless once they are in the state.
import {
  for_each = toset(local.services)
  to       = aws_ecr_repository.service[each.key]
  id       = "getaudits-dev-${each.key}"
}
