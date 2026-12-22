output "site_url" { value = local.site_url }
output "web_bucket" { value = aws_s3_bucket.web.bucket }
output "distribution_id" { value = aws_cloudfront_distribution.web.id }
output "user_pool_id" { value = aws_cognito_user_pool.main.id }
output "user_pool_client_id" { value = aws_cognito_user_pool_client.web.id }
output "database_host" { value = local.database_host }
output "database_secret_arn" { value = aws_secretsmanager_secret.database.arn }
output "image_repositories" { value = { for k, r in aws_ecr_repository.service : k => r.name } }
