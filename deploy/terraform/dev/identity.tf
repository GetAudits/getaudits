# Cognito user pool with the pre token trigger and the sign-in trigger (009 T31), the web client
# and the hosted UI domain, as the CDK base stack. Trigger code is in deploy/lambdas.
locals {
  lambdas           = "${path.module}/../../lambdas"
  platform_internal = "${local.name}-platform-internal"
}

data "archive_file" "trigger" {
  for_each    = toset(["pre_token", "sign_in"])
  type        = "zip"
  source_dir  = "${local.lambdas}/${each.key}"
  output_path = "${path.module}/.terraform/${each.key}.zip"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "trigger" {
  for_each           = data.archive_file.trigger
  name               = "${local.name}-${replace(each.key, "_", "-")}-trigger"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "trigger_logs" {
  for_each   = aws_iam_role.trigger
  role       = each.value.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "sign_in_invokes_platform" {
  name = "invoke-platform-internal"
  role = aws_iam_role.trigger["sign_in"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = "arn:${data.aws_partition.current.partition}:lambda:${var.region}:${local.account}:function:${local.platform_internal}"
    }]
  })
}

resource "aws_lambda_function" "trigger" {
  for_each         = data.archive_file.trigger
  function_name    = "${local.name}-${replace(each.key, "_", "-")}"
  role             = aws_iam_role.trigger[each.key].arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = each.value.output_path
  source_code_hash = each.value.output_base64sha256
  # Cognito waits 5 seconds for a trigger and retries a timeout. Lambda gives CPU by memory: at
  # 128 MB loading boto3 alone could use the 5 seconds (#678).
  timeout     = 5
  memory_size = each.key == "sign_in" ? 1024 : 128
  environment {
    variables = each.key == "sign_in" ? { GETAUDITS_PLATFORM_FUNCTION = local.platform_internal } : {}
  }
}

resource "aws_cognito_user_pool" "main" {
  name                     = local.name
  user_pool_tier           = "ESSENTIALS"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  deletion_protection      = "ACTIVE"

  admin_create_user_config {
    allow_admin_create_user_only = true
    invite_message_template {
      email_subject = "You are invited to GetAudits"
      email_message = "You have been invited to GetAudits. Sign in with the email address {username} and the temporary password {####}, then choose your own password. The temporary password works for 7 days."
      sms_message   = "Your GetAudits username is {username} and temporary password is {####}."
    }
  }

  # 031: a second step is each person's choice, or their organisation's rule, which the platform
  # enforces. Codes come from an authenticator app only.
  mfa_configuration = "OPTIONAL"
  software_token_mfa_configuration { enabled = true }

  password_policy {
    minimum_length                   = 8
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 7
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  schema {
    name                = "tenant_id"
    attribute_data_type = "String"
    mutable             = false
    string_attribute_constraints {
      min_length = 1
      max_length = 64
    }
  }

  lambda_config {
    pre_token_generation_config {
      lambda_arn     = aws_lambda_function.trigger["pre_token"].arn
      lambda_version = "V2_0"
    }
    pre_authentication             = aws_lambda_function.trigger["sign_in"].arn
    define_auth_challenge          = aws_lambda_function.trigger["sign_in"].arn
    create_auth_challenge          = aws_lambda_function.trigger["sign_in"].arn
    verify_auth_challenge_response = aws_lambda_function.trigger["sign_in"].arn
  }

  lifecycle { prevent_destroy = true }
}

resource "aws_lambda_permission" "cognito" {
  for_each      = aws_lambda_function.trigger
  statement_id  = "cognito"
  action        = "lambda:InvokeFunction"
  function_name = each.value.function_name
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.main.arn
}

resource "aws_cognito_user_pool_client" "web" {
  name            = "web"
  user_pool_id    = aws_cognito_user_pool.main.id
  generate_secret = false
  # Custom auth is the mobile code sign-in; the admin password flow is GetAudits' own email and
  # password page (013 T9), callable only by the platform with AWS credentials. The browser gets
  # no password flow of its own (009 T28).
  explicit_auth_flows                  = ["ALLOW_CUSTOM_AUTH", "ALLOW_ADMIN_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  auth_session_validity                = 3
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile", "aws.cognito.signin.user.admin"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = ["${local.site_url}/auth/callback"]
  logout_urls                          = ["${local.site_url}/login"]
  prevent_user_existence_errors        = "ENABLED"
}

# Hosted UI prefixes are unique across a region, so a short random suffix keeps it free.
resource "random_id" "hosted_ui" {
  byte_length = 3
}

resource "aws_cognito_user_pool_domain" "hosted_ui" {
  domain       = "${local.name}-${random_id.hosted_ui.hex}"
  user_pool_id = aws_cognito_user_pool.main.id
}

# Cognito waits at most 5 seconds for a trigger, and the sign-in trigger asks the platform internal
# function for the tenant's sign-in rules. That function's cold start (a container image opening
# its database pool) took over 6 seconds, so a sign-in after a quiet spell failed with "Error in
# authentication" (013 T9). A call every 5 minutes keeps one instance warm. The empty payload is
# refused at once, before any database work, so the call costs only the start.
resource "aws_cloudwatch_event_rule" "keep_platform_internal_warm" {
  name                = "${local.name}-keep-platform-internal-warm"
  description         = "Keeps the platform internal function warm for the Cognito sign-in trigger"
  schedule_expression = "rate(5 minutes)"
}

resource "aws_cloudwatch_event_target" "keep_platform_internal_warm" {
  rule  = aws_cloudwatch_event_rule.keep_platform_internal_warm.name
  arn   = "arn:${data.aws_partition.current.partition}:lambda:${var.region}:${local.account}:function:${local.platform_internal}"
  input = "{}"
}

resource "aws_lambda_permission" "keep_platform_internal_warm" {
  statement_id  = "keep-warm"
  action        = "lambda:InvokeFunction"
  function_name = local.platform_internal
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.keep_platform_internal_warm.arn
}
