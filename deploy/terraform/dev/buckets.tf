# Private, encrypted, TLS-only service buckets, kept when the stage is removed (as the CDK stacks).
# Upload buckets let the browser post from the site only; removed files expire after 30 days.
locals {
  buckets = {
    "forms-requests"       = { cors = true, removed = true, expire_days = 0, prefix = "" }
    "audits-attachments"   = { cors = true, removed = true, expire_days = 0, prefix = "" }
    "actions-evidence"     = { cors = true, removed = true, expire_days = 0, prefix = "" }
    "reports-files"        = { cors = true, removed = true, expire_days = 0, prefix = "" }
    "workflows-signatures" = { cors = true, removed = false, expire_days = 0, prefix = "" }
    "media-reports"        = { cors = false, removed = false, expire_days = 30, prefix = "" }
    "copilot-uploads"      = { cors = true, removed = false, expire_days = 1, prefix = "uploads/" }
  }
}

resource "aws_s3_bucket" "service" {
  for_each      = local.buckets
  bucket_prefix = "${local.name}-${each.key}-"
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_public_access_block" "service" {
  for_each                = aws_s3_bucket.service
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "service" {
  for_each = aws_s3_bucket.service
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_s3_bucket_policy" "service_tls" {
  for_each = aws_s3_bucket.service
  bucket   = each.value.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "TlsOnly"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [each.value.arn, "${each.value.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_s3_bucket_cors_configuration" "service" {
  for_each = { for k, b in local.buckets : k => b if b.cors }
  bucket   = aws_s3_bucket.service[each.key].id
  cors_rule {
    allowed_methods = ["POST"]
    allowed_origins = [local.site_url]
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "service" {
  for_each = aws_s3_bucket.service
  bucket   = each.value.id
  rule {
    id     = "incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload { days_after_initiation = 1 }
  }
  dynamic "rule" {
    for_each = local.buckets[each.key].removed ? [1] : []
    content {
      id     = "removed-files"
      status = "Enabled"
      filter {
        tag {
          key   = "state"
          value = "removed"
        }
      }
      expiration { days = 30 }
    }
  }
  dynamic "rule" {
    for_each = local.buckets[each.key].expire_days > 0 ? [1] : []
    content {
      id     = "expire"
      status = "Enabled"
      filter { prefix = local.buckets[each.key].prefix }
      expiration { days = local.buckets[each.key].expire_days }
    }
  }
}

locals {
  bucket_name = { for k, b in aws_s3_bucket.service : k => b.bucket }
  bucket_arn  = { for k, b in aws_s3_bucket.service : k => b.arn }
}
