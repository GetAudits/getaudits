# One GetAudits service: API, migration and event functions from the service image, behind an
# HTTP API (or a streaming function URL), as the CDK ServiceStack. Functions connect to the
# database directly in dev (feature 013 plan: no RDS Proxy in dev).
locals {
  fn           = "${var.name}-${var.service}"
  role         = "${var.service}_app"
  package      = "getaudits_${var.service}"
  app_url      = "postgresql://${local.role}:${random_password.app.result}@${var.database_host}:5432/getaudits?sslmode=require"
  uvicorn      = ["--host", "0.0.0.0", "--port", "8080"]
  alert_topics = [var.alert_topic_arn]
  event_functions = merge(
    var.relay ? { relay = { module = "relay_app", environment = { GETAUDITS_EVENTS_TOPIC_ARN = var.events_topic_arn }, timeout = 60 } } : {},
    { for k, q in var.queue_functions : k => { module = q.module, environment = {}, timeout = 60 } },
    var.internal ? { internal = { module = "internal_app", environment = { AWS_LWA_PASS_THROUGH_PATH = "/invoke" }, timeout = 60 } } : {},
    { for k, s in var.sweepers : k => { module = s.module, environment = s.environment, timeout = s.timeout } },
  )
  schedules = merge(
    var.relay ? { relay = "rate(1 minute)" } : {},
    { for k, s in var.sweepers : k => s.schedule },
  )
}

# Letters and digits only, so the password is safe inside a connection URL.
resource "random_password" "app" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "app" {
  name                    = "${local.fn}-app"
  description             = "${local.role} database role (set by the migration function)"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id     = aws_secretsmanager_secret.app.id
  secret_string = jsonencode({ username = local.role, password = random_password.app.result })
}

resource "aws_security_group" "functions" {
  name        = "${local.fn}-functions"
  description = "${var.service} functions"
  vpc_id      = var.vpc_id
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_vpc_security_group_ingress_rule" "functions_to_database" {
  security_group_id            = var.database_security_group_id
  referenced_security_group_id = aws_security_group.functions.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "${var.service} functions to postgres"
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "functions" {
  name               = "${local.fn}-functions"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "vpc" {
  role       = aws_iam_role.functions.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "extra" {
  count = length(var.policy_statements) > 0 || var.relay || length(var.queue_functions) > 0 ? 1 : 0
  name  = "service"
  role  = aws_iam_role.functions.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      var.policy_statements,
      var.relay ? [{ Effect = "Allow", Action = "sns:Publish", Resource = var.events_topic_arn }] : [],
      length(var.queue_functions) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
        Resource = [for q in var.queue_functions : q.queue_arn]
      }],
    )
  })
}

resource "aws_cloudwatch_log_group" "functions" {
  for_each          = toset(concat(["api", "migrate"], keys(local.event_functions), keys(var.http_functions)))
  name              = "/aws/lambda/${local.fn}-${each.key}"
  retention_in_days = 90
}

resource "aws_lambda_function" "api" {
  function_name = "${local.fn}-api"
  role          = aws_iam_role.functions.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  memory_size   = 1024
  # An HTTP API waits 30 seconds at most; a streamed answer may take minutes (010 T10).
  timeout = var.streaming ? 300 : 29
  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = [aws_security_group.functions.id]
  }
  environment {
    variables = merge(
      var.streaming ? { AWS_LWA_INVOKE_MODE = "response_stream" } : {},
      {
        GETAUDITS_DATABASE_URL      = local.app_url
        GETAUDITS_REGION            = var.region
        GETAUDITS_COGNITO_ISSUER    = var.cognito_issuer
        GETAUDITS_COGNITO_CLIENT_ID = var.cognito_client_id
        GETAUDITS_JWKS_URL          = "${var.cognito_issuer}/.well-known/jwks.json"
      },
      var.api_environment,
    )
  }
  depends_on = [aws_cloudwatch_log_group.functions, aws_iam_role_policy_attachment.vpc]
  # The pipeline moves functions to each new image (001 plan A26); Terraform does not move them back.
  lifecycle { ignore_changes = [image_uri] }
}

# More HTTP functions from the same image, such as the public API v1 app and its key authorizer
# (013 T6, as the CDK public-api stack): same role, network and settings as the API function.
resource "aws_lambda_function" "http" {
  for_each      = var.http_functions
  function_name = "${local.fn}-${each.key}"
  role          = aws_iam_role.functions.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  memory_size   = 1024
  timeout       = 29
  image_config {
    command = concat(["uvicorn", "${local.package}.${each.value.module}:app"], local.uvicorn)
  }
  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = [aws_security_group.functions.id]
  }
  environment {
    variables = merge(
      {
        GETAUDITS_DATABASE_URL      = local.app_url
        GETAUDITS_REGION            = var.region
        GETAUDITS_COGNITO_ISSUER    = var.cognito_issuer
        GETAUDITS_COGNITO_CLIENT_ID = var.cognito_client_id
        GETAUDITS_JWKS_URL          = "${var.cognito_issuer}/.well-known/jwks.json"
      },
      var.own_access_keys ? { GETAUDITS_ACCESS_JWKS_URL = "${aws_apigatewayv2_api.api[0].api_endpoint}/api/${var.service}/access-keys.json" } : {},
      each.value.environment,
    )
  }
  depends_on = [aws_cloudwatch_log_group.functions, aws_iam_role_policy_attachment.vpc]
  lifecycle { ignore_changes = [image_uri] }
}

# Same image running the migration app; the pipeline invokes it before the API moves (FR-001-20).
resource "aws_lambda_function" "migrate" {
  function_name = "${local.fn}-migrate"
  role          = aws_iam_role.functions.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  memory_size   = 512
  timeout       = 300
  image_config {
    command = concat(["uvicorn", "${local.package}.migrate_app:app"], local.uvicorn)
  }
  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = [aws_security_group.functions.id]
  }
  environment {
    variables = merge({
      GETAUDITS_MIGRATION_DATABASE_URL = "postgresql://postgres:${var.master_password}@${var.database_host}:5432/getaudits?sslmode=require"
      GETAUDITS_APP_PASSWORD           = random_password.app.result
      GETAUDITS_MIGRATIONS_DIR         = "/app/migrations"
      AWS_LWA_READINESS_CHECK_PATH     = "/health"
    }, var.migrate_uses_app_url ? { GETAUDITS_DATABASE_URL = local.app_url } : {}, var.migrate_environment)
  }
  depends_on = [aws_cloudwatch_log_group.functions, aws_iam_role_policy_attachment.vpc]
  lifecycle { ignore_changes = [image_uri] }
}

# Relay, consumer, internal and sweepers: the service image running one of its event apps behind
# the Web Adapter; non-HTTP invocations are posted to /events (plan A3, A4).
resource "aws_lambda_function" "event" {
  for_each      = local.event_functions
  function_name = "${local.fn}-${each.key}"
  role          = aws_iam_role.functions.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  memory_size   = 512
  timeout       = each.value.timeout
  image_config {
    command = concat(["uvicorn", "${local.package}.${each.value.module}:app"], local.uvicorn)
  }
  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = [aws_security_group.functions.id]
  }
  environment {
    variables = merge(
      {
        GETAUDITS_DATABASE_URL       = local.app_url
        AWS_LWA_READINESS_CHECK_PATH = "/health"
        AWS_LWA_PASS_THROUGH_PATH    = "/events"
      },
      var.event_environment,
      each.value.environment,
    )
  }
  depends_on = [aws_cloudwatch_log_group.functions, aws_iam_role_policy_attachment.vpc]
  lifecycle { ignore_changes = [image_uri] }
}

resource "aws_cloudwatch_event_rule" "schedule" {
  for_each            = local.schedules
  name                = "${local.fn}-${each.key}"
  description         = "Run the ${var.service} ${each.key}"
  schedule_expression = each.value
}

resource "aws_cloudwatch_event_target" "schedule" {
  for_each = local.schedules
  rule     = aws_cloudwatch_event_rule.schedule[each.key].name
  arn      = aws_lambda_function.event[each.key].arn
  retry_policy {
    maximum_retry_attempts       = 0
    maximum_event_age_in_seconds = 60
  }
}

resource "aws_lambda_permission" "schedule" {
  for_each      = local.schedules
  statement_id  = "schedule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.event[each.key].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule[each.key].arn
}

resource "aws_lambda_event_source_mapping" "queue" {
  for_each                = var.queue_functions
  event_source_arn        = each.value.queue_arn
  function_name           = aws_lambda_function.event[each.key].arn
  batch_size              = 10
  function_response_types = ["ReportBatchItemFailures"]
}

resource "aws_cloudwatch_metric_alarm" "errors" {
  for_each            = aws_lambda_function.event
  alarm_name          = "${each.value.function_name}-errors"
  alarm_description   = "The ${var.service} ${each.key} function failed; see its log."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = each.value.function_name }
  statistic           = "Sum"
  period              = 900
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alert_topics
  ok_actions          = local.alert_topics
}

# What people use: a failed or timed out request is a failure they saw. More than a couple in a
# quarter of an hour is worth a look; one can be a dropped connection.
resource "aws_cloudwatch_metric_alarm" "api_errors" {
  alarm_name          = "${aws_lambda_function.api.function_name}-errors"
  alarm_description   = "The ${var.service} API function crashed or timed out; see its log."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.api.function_name }
  statistic           = "Sum"
  period              = 900
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alert_topics
  ok_actions          = local.alert_topics
}

resource "aws_cloudwatch_metric_alarm" "api_throttles" {
  alarm_name          = "${aws_lambda_function.api.function_name}-throttles"
  alarm_description   = "Lambda turned requests to the ${var.service} API function away; raise the account's concurrency or look for a burst of requests."
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = { FunctionName = aws_lambda_function.api.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alert_topics
  ok_actions          = local.alert_topics
}

# The API answers 5xx without the function failing when the service catches the error itself.
resource "aws_cloudwatch_metric_alarm" "api_server_errors" {
  count               = var.streaming ? 0 : 1
  alarm_name          = "${local.fn}-api-5xx"
  alarm_description   = "The ${var.service} API answered with 5xx errors; see its log."
  namespace           = "AWS/ApiGateway"
  metric_name         = "5xx"
  dimensions          = { ApiId = aws_apigatewayv2_api.api[0].id }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alert_topics
  ok_actions          = local.alert_topics
}

# The same for a service answering through a function URL (copilot), which has no HTTP API.
resource "aws_cloudwatch_metric_alarm" "url_server_errors" {
  count               = var.streaming ? 1 : 0
  alarm_name          = "${aws_lambda_function.api.function_name}-5xx"
  alarm_description   = "The ${var.service} API answered with 5xx errors; see its log."
  namespace           = "AWS/Lambda"
  metric_name         = "Url5xxCount"
  dimensions          = { FunctionName = aws_lambda_function.api.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alert_topics
  ok_actions          = local.alert_topics
}

# HTTP API routing /api/<service>/* to the API function, or a streaming function URL.
resource "aws_apigatewayv2_api" "api" {
  count         = var.streaming ? 0 : 1
  name          = local.fn
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "api" {
  count                  = var.streaming ? 0 : 1
  api_id                 = aws_apigatewayv2_api.api[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "api" {
  count     = var.streaming ? 0 : 1
  api_id    = aws_apigatewayv2_api.api[0].id
  route_key = "ANY /api/${var.service}/{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.api[0].id}"
}

resource "aws_apigatewayv2_stage" "api" {
  count       = var.streaming ? 0 : 1
  api_id      = aws_apigatewayv2_api.api[0].id
  name        = "$default"
  auto_deploy = true
  # A flood of calls is turned away before it starts more copies of the service or uses up the
  # database's connections (026).
  default_route_settings {
    throttling_rate_limit  = 100
    throttling_burst_limit = 200
  }
}

resource "aws_lambda_permission" "api" {
  count         = var.streaming ? 0 : 1
  statement_id  = "http-api"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api[0].execution_arn}/*/*"
}

resource "aws_lambda_function_url" "api" {
  count              = var.streaming ? 1 : 0
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"
  invoke_mode        = "RESPONSE_STREAM"
}
