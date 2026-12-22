output "api_domain" {
  value = var.streaming ? split("/", aws_lambda_function_url.api[0].function_url)[2] : split("/", aws_apigatewayv2_api.api[0].api_endpoint)[2]
}
output "api_function" { value = aws_lambda_function.api }
output "migrate_function_name" { value = aws_lambda_function.migrate.function_name }
output "event_functions" { value = { for k, f in aws_lambda_function.event : k => f.function_name } }
output "http_functions" { value = aws_lambda_function.http }
output "internal_function_arn" { value = var.internal ? aws_lambda_function.event["internal"].arn : null }
output "role_name" { value = aws_iam_role.functions.name }
output "app_database_url" {
  value     = local.app_url
  sensitive = true
}
output "api_endpoint" {
  value = var.streaming ? trimsuffix(aws_lambda_function_url.api[0].function_url, "/") : aws_apigatewayv2_api.api[0].api_endpoint
}
