# Public API v1 (feature 011; 013 T6, as the CDK public-api stack).
# - A regional REST API with /v1 routes to each service's public function. The key source is
#   AUTHORIZER: the usage plan counts requests by the key the authorizer names, and the secret
#   never reaches the gateway (011 plan A6). Every route needs a key except the reference.
# - A TOKEN authorizer (the platform's authorizer function), result caching off so a revoked key
#   is refused on its next request (plan A5). TOKEN, not REQUEST: the Lambda Web Adapter forwards
#   a REQUEST event, which looks like an HTTP request, to the app as that request instead of to
#   /events; a TOKEN event (token and methodArn) reaches /events as it is. Gateway responses give 401 and 429 in the
#   GetAudits error shape.
# - The usage plan getaudits-<stage>-public (10 a second, burst 20, 100,000 a day). The platform
#   finds it by that name to add each new key.
# - Access logs, a 5xx alarm on the API and throttle alarms on the functions.
locals {
  public_name = "${local.name}-public"
  # The public paths each service answers (the authorizer's SERVICE_PATHS, plan A4).
  public_paths = {
    platform  = ["locations", "users", "departments"]
    audits    = ["audits"]
    actions   = ["actions"]
    schedules = ["schedules", "occurrences"]
    analytics = ["reporting"]
  }
  public_routes = merge([for service, segments in local.public_paths : {
    for segment in segments : segment => service
  }]...)
  public_functions = {
    platform  = module.platform.http_functions["public"]
    audits    = module.audits.http_functions["public"]
    actions   = module.actions.http_functions["public"]
    schedules = module.schedules.http_functions["public"]
    analytics = module.analytics.http_functions["public"]
  }
  public_authorizer = module.platform.http_functions["authorizer"]
  # Gateway refusals in the GetAudits error shape. A Deny carries its reason (missing_key,
  # invalid_key, key_revoked, key_expired, tenant_inactive) as the code. A used-up daily quota
  # says retry in an hour: the gateway cannot tell the time to the next period (FR-011-05).
  gateway_responses = {
    ACCESS_DENIED  = { status = "401", code = "$context.authorizer.reason", message = "The API key is not valid", retry = "" }
    UNAUTHORIZED   = { status = "401", code = "missing_key", message = "Send the key as Authorization: Bearer", retry = "" }
    THROTTLED      = { status = "429", code = "rate_limited", message = "Too many requests; retry later", retry = "1" }
    QUOTA_EXCEEDED = { status = "429", code = "quota_exceeded", message = "The daily request quota is used up", retry = "3600" }
    DEFAULT_5XX    = { status = "502", code = "unavailable", message = "The API could not answer; retry later", retry = "" }
  }
}

resource "aws_api_gateway_rest_api" "public" {
  name           = local.public_name
  description    = "GetAudits public API v1 (${var.stage})"
  api_key_source = "AUTHORIZER"
  endpoint_configuration { types = ["REGIONAL"] }
}

resource "aws_api_gateway_authorizer" "keys" {
  name                             = "${local.public_name}-keys"
  rest_api_id                      = aws_api_gateway_rest_api.public.id
  type                             = "TOKEN"
  authorizer_uri                   = local.public_authorizer.invoke_arn
  identity_source                  = "method.request.header.Authorization"
  authorizer_result_ttl_in_seconds = 0
}

resource "aws_api_gateway_resource" "v1" {
  rest_api_id = aws_api_gateway_rest_api.public.id
  parent_id   = aws_api_gateway_rest_api.public.root_resource_id
  path_part   = "v1"
}

resource "aws_api_gateway_resource" "segment" {
  for_each    = local.public_routes
  rest_api_id = aws_api_gateway_rest_api.public.id
  parent_id   = aws_api_gateway_resource.v1.id
  path_part   = each.key
}

resource "aws_api_gateway_resource" "proxy" {
  for_each    = local.public_routes
  rest_api_id = aws_api_gateway_rest_api.public.id
  parent_id   = aws_api_gateway_resource.segment[each.key].id
  path_part   = "{proxy+}"
}

locals {
  # `/v1/reporting` itself is not a route; its children are.
  public_methods = merge(
    { for segment, service in local.public_routes : "${segment}" => { resource = aws_api_gateway_resource.segment[segment].id, service = service } if service != "analytics" },
    { for segment, service in local.public_routes : "${segment}/proxy" => { resource = aws_api_gateway_resource.proxy[segment].id, service = service } },
  )
}

resource "aws_api_gateway_method" "public" {
  for_each         = local.public_methods
  rest_api_id      = aws_api_gateway_rest_api.public.id
  resource_id      = each.value.resource
  http_method      = "ANY"
  authorization    = "CUSTOM"
  authorizer_id    = aws_api_gateway_authorizer.keys.id
  api_key_required = true
}

resource "aws_api_gateway_integration" "public" {
  for_each                = local.public_methods
  rest_api_id             = aws_api_gateway_rest_api.public.id
  resource_id             = each.value.resource
  http_method             = aws_api_gateway_method.public[each.key].http_method
  type                    = "AWS_PROXY"
  integration_http_method = "POST"
  uri                     = local.public_functions[each.value.service].invoke_arn
}

# The reference is public: developers read it before they have a key (FR-011-11).
resource "aws_api_gateway_resource" "openapi" {
  rest_api_id = aws_api_gateway_rest_api.public.id
  parent_id   = aws_api_gateway_resource.v1.id
  path_part   = "openapi.json"
}

resource "aws_api_gateway_method" "openapi" {
  rest_api_id      = aws_api_gateway_rest_api.public.id
  resource_id      = aws_api_gateway_resource.openapi.id
  http_method      = "GET"
  authorization    = "NONE"
  api_key_required = false
}

resource "aws_api_gateway_integration" "openapi" {
  rest_api_id             = aws_api_gateway_rest_api.public.id
  resource_id             = aws_api_gateway_resource.openapi.id
  http_method             = aws_api_gateway_method.openapi.http_method
  type                    = "AWS_PROXY"
  integration_http_method = "POST"
  uri                     = local.public_functions["platform"].invoke_arn
}

resource "aws_api_gateway_gateway_response" "public" {
  for_each      = local.gateway_responses
  rest_api_id   = aws_api_gateway_rest_api.public.id
  response_type = each.key
  status_code   = each.value.status
  response_templates = {
    "application/json" = "{\"error\": {\"code\": \"${each.value.code}\", \"message\": \"${each.value.message}\", \"details\": null, \"requestId\": \"$context.requestId\"}}"
  }
  response_parameters = each.value.retry == "" ? {} : {
    "gatewayresponse.header.Retry-After" = "'${each.value.retry}'"
  }
}

resource "aws_lambda_permission" "public" {
  for_each      = local.public_functions
  statement_id  = "public-api"
  action        = "lambda:InvokeFunction"
  function_name = each.value.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.public.execution_arn}/*/*"
}

resource "aws_lambda_permission" "public_authorizer" {
  statement_id  = "public-api-authorizer"
  action        = "lambda:InvokeFunction"
  function_name = local.public_authorizer.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.public.execution_arn}/authorizers/${aws_api_gateway_authorizer.keys.id}"
}

resource "aws_api_gateway_deployment" "public" {
  rest_api_id = aws_api_gateway_rest_api.public.id
  # A new deployment whenever a route, method, integration or response changes.
  triggers = {
    redeploy = sha1(jsonencode([
      aws_api_gateway_resource.segment, aws_api_gateway_resource.proxy, aws_api_gateway_resource.openapi,
      aws_api_gateway_method.public, aws_api_gateway_method.openapi,
      aws_api_gateway_integration.public, aws_api_gateway_integration.openapi,
      aws_api_gateway_gateway_response.public, aws_api_gateway_authorizer.keys,
    ]))
  }
  lifecycle { create_before_destroy = true }
}

# API Gateway writes logs through one role per account and region; this account had none.
resource "aws_iam_role" "api_gateway_logs" {
  name = "${local.name}-api-gateway-logs"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "apigateway.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "api_gateway_logs" {
  role       = aws_iam_role.api_gateway_logs.name
  policy_arn = "${local.arn_prefix}:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs"
}

resource "aws_api_gateway_account" "logs" {
  cloudwatch_role_arn = aws_iam_role.api_gateway_logs.arn
  depends_on          = [aws_iam_role_policy_attachment.api_gateway_logs]
}

resource "aws_cloudwatch_log_group" "public_access" {
  name              = "/getaudits/${var.stage}/public-api"
  retention_in_days = 365
}

resource "aws_api_gateway_stage" "public" {
  rest_api_id   = aws_api_gateway_rest_api.public.id
  deployment_id = aws_api_gateway_deployment.public.id
  stage_name    = "api"
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.public_access.arn
    format = jsonencode({
      requestId  = "$context.requestId", ip = "$context.identity.sourceIp", requestTime = "$context.requestTime",
      httpMethod = "$context.httpMethod", resourcePath = "$context.resourcePath", status = "$context.status",
      protocol   = "$context.protocol", responseLength = "$context.responseLength"
    })
  }
  depends_on = [aws_api_gateway_account.logs]
}

resource "aws_api_gateway_method_settings" "public" {
  rest_api_id = aws_api_gateway_rest_api.public.id
  stage_name  = aws_api_gateway_stage.public.stage_name
  method_path = "*/*"
  settings {
    logging_level      = "ERROR"
    metrics_enabled    = true
    data_trace_enabled = false
  }
}

resource "aws_api_gateway_usage_plan" "public" {
  name        = local.public_name
  description = "Default limits for every public API key (011 plan A6)"
  api_stages {
    api_id = aws_api_gateway_rest_api.public.id
    stage  = aws_api_gateway_stage.public.stage_name
  }
  throttle_settings {
    rate_limit  = 10
    burst_limit = 20
  }
  quota_settings {
    limit  = 100000
    period = "DAY"
  }
}

resource "aws_cloudwatch_metric_alarm" "public_server_errors" {
  alarm_name          = "${local.public_name}-server-errors"
  alarm_description   = "The public API answered with 5xx errors; see the access log."
  namespace           = "AWS/ApiGateway"
  metric_name         = "5XXError"
  dimensions          = { ApiName = aws_api_gateway_rest_api.public.name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "public_throttles" {
  for_each            = merge(local.public_functions, { authorizer = local.public_authorizer })
  alarm_name          = "${local.public_name}-${each.key}-throttles"
  alarm_description   = "The public API ${each.key} function was throttled by Lambda; callers got errors. Raise its concurrency or look for a burst of requests."
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = { FunctionName = each.value.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

output "public_api_url" {
  description = "The public API address; customers read <url>/v1/openapi.json."
  value       = "${aws_api_gateway_stage.public.invoke_url}/"
}

output "public_usage_plan" { value = aws_api_gateway_usage_plan.public.name }
