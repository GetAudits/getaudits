# The 12 services (as the CDK service stacks). Each uses modules/service; this file adds only what
# is each service's own: buckets, keys, other services' internal functions, SES, Bedrock.
locals {
  image      = { for s in local.services : s => "${aws_ecr_repository.service[s].repository_url}:${var.image_tag}" }
  issuer     = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.main.id}"
  arn_prefix = "arn:${data.aws_partition.current.partition}"
  internal   = { for s in local.services : s => "${local.name}-${s}-internal" }
  invoke = { for s in local.services : s => {
    Effect   = "Allow"
    Action   = "lambda:InvokeFunction"
    Resource = "${local.arn_prefix}:lambda:${var.region}:${local.account}:function:${local.name}-${s}-internal"
  } }
  bucket_rw = { for k, arn in local.bucket_arn : k => {
    Effect   = "Allow"
    Action   = ["s3:PutObject", "s3:PutObjectTagging", "s3:AbortMultipartUpload", "s3:GetObject", "s3:GetObjectTagging", "s3:ListBucket", "s3:GetBucketLocation", "s3:DeleteObject"]
    Resource = [arn, "${arn}/*"]
  } }
  access_jwks = { GETAUDITS_ACCESS_JWKS_URL = "${module.platform.api_endpoint}/api/platform/access-keys.json" }
  site_env    = { GETAUDITS_PUBLIC_ORIGIN = local.site_url }
  # 026: each API refuses what did not come through the site, from one of its pages. Switched on
  # by a second apply, once CloudFront sends the header (runbook).
  edge_env = var.edge_guard ? {
    GETAUDITS_EDGE_SECRET     = random_password.keys["edge"].result
    GETAUDITS_EDGE_ORIGIN     = local.site_url
    GETAUDITS_EDGE_PER_MINUTE = "600"
  } : {}

  reports_env = {
    GETAUDITS_REPORT_FILES_BUCKET = local.bucket_name["reports-files"]
    GETAUDITS_REPORT_LINK_KEY     = random_password.keys["reports-link-key"].result
    GETAUDITS_AUDITS_FUNCTION     = local.internal["audits"]
    GETAUDITS_PLATFORM_FUNCTION   = local.internal["platform"]
  }
  notifications_env = merge(local.site_env, local.email_environment, {
    GETAUDITS_WEBHOOK_KEY       = random_id.webhook_key.hex
    GETAUDITS_PLATFORM_FUNCTION = local.internal["platform"]
  })
  joining_env = merge(local.site_env, local.email_environment, {
    GETAUDITS_JOINING_LINK_KEY  = random_password.keys["joining-link-key"].result
    GETAUDITS_PLATFORM_FUNCTION = local.internal["platform"]
  })
  analytics_env = {
    GETAUDITS_AUDITS_FUNCTION    = local.internal["audits"]
    GETAUDITS_SCHEDULES_FUNCTION = local.internal["schedules"]
    GETAUDITS_ACTIONS_FUNCTION   = local.internal["actions"]
    GETAUDITS_PLATFORM_FUNCTION  = local.internal["platform"]
    GETAUDITS_FORMS_FUNCTION     = local.internal["forms"]
  }
  media_env = {
    GETAUDITS_MEDIA_FILES_BUCKET = local.bucket_name["media-reports"]
    GETAUDITS_AUDITS_FUNCTION    = local.internal["audits"]
    GETAUDITS_ACTIONS_FUNCTION   = local.internal["actions"]
  }
  # Copilot on Amazon Bedrock (010 T10): the model runs in ai_region (default the stage's region).
  ai_region = var.ai_region == "" ? var.region : var.ai_region
  ai_env = merge(
    { GETAUDITS_AI_BACKEND = "bedrock", GETAUDITS_AI_REGION = local.ai_region },
    var.ai_model == "" ? {} : { GETAUDITS_AI_MODEL = var.ai_model },
    var.ai_monthly_tokens == "" ? {} : { GETAUDITS_AI_MONTHLY_TOKENS = var.ai_monthly_tokens },
  )
  # 009 T31: mobile codes by SMS, only once the runbook's SMS steps are done.
  sms_env = var.sms.enabled ? merge({ GETAUDITS_SMS = "sns" }, { for k, v in {
    GETAUDITS_SMS_SENDER_ID          = var.sms.sender_id
    GETAUDITS_SMS_ENTITY_ID          = var.sms.entity_id
    GETAUDITS_SMS_TEMPLATE_ID        = var.sms.template_id
    GETAUDITS_SMS_VERIFY_TEMPLATE_ID = var.sms.verify_template_id
  } : k => v if v != "" }) : {}
  # Publishing to a phone number has no resource ARN; SNS needs "*" for it.
  sms_policy = var.sms.enabled ? [{ Effect = "Allow", Action = "sns:Publish", Resource = "*" }] : []
}

resource "random_password" "keys" {
  for_each = toset(["actions-third-party", "edge", "joining-link-key", "platform-sign-up", "reports-link-key"])
  length   = 64
  special  = false
}

# AES key for webhook secrets, 64 hex characters (009 plan A15).
resource "random_id" "webhook_key" {
  byte_length = 32
}

# Access grants: ES256 with an asymmetric KMS key that never leaves KMS (ADR-005).
resource "aws_kms_key" "access_grant" {
  description              = "${local.name} access grant signing key (ADR-005)"
  key_usage                = "SIGN_VERIFY"
  customer_master_key_spec = "ECC_NIST_P256"
  deletion_window_in_days  = 30
  lifecycle { prevent_destroy = true }
}

module "platform" {
  source          = "../modules/service"
  alert_topic_arn = aws_sns_topic.alerts.arn
  service         = "platform"
  # Public API v1 (011, 013 T6): the public app and the key authorizer that signs access grants.
  http_functions = {
    public = { module = "public_main", environment = {
      GETAUDITS_USER_POOL_ID = aws_cognito_user_pool.main.id
      GETAUDITS_IDENTITY     = "cognito"
    } }
    authorizer = { module = "authorizer_main", environment = {
      GETAUDITS_ACCESS_SIGNER      = "kms"
      GETAUDITS_ACCESS_KMS_KEY_ID  = aws_kms_key.access_grant.key_id
      AWS_LWA_PASS_THROUGH_PATH    = "/events"
      AWS_LWA_READINESS_CHECK_PATH = "/health"
    } }
  }
  own_access_keys            = true
  image_uri                  = local.image["platform"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  internal                   = true
  # 033: the internal function makes accounts for people who join by invitation.
  event_environment = merge(var.staff_tenant == "" ? {} : { GETAUDITS_STAFF_TENANT = var.staff_tenant }, {
    GETAUDITS_USER_POOL_ID     = aws_cognito_user_pool.main.id
    GETAUDITS_IDENTITY         = "cognito"
    GETAUDITS_SIGN_UP_HASH_KEY = random_password.keys["platform-sign-up"].result
  })
  queue_functions = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["platform"].arn } }
  api_environment = merge(local.edge_env, local.sms_env, local.site_env, local.email_environment, var.staff_tenant == "" ? {} : { GETAUDITS_STAFF_TENANT = var.staff_tenant }, var.support_email == "" ? {} : { GETAUDITS_SUPPORT_EMAIL = var.support_email }, {
    GETAUDITS_USER_POOL_ID          = aws_cognito_user_pool.main.id
    GETAUDITS_IDENTITY              = "cognito"
    GETAUDITS_RAZORPAY_SECRET_NAME  = "${local.name}-razorpay"
    GETAUDITS_STAGE                 = var.stage # 022: this stage's Razorpay plan ids
    GETAUDITS_ACCESS_SIGNER         = "kms"
    GETAUDITS_ACCESS_KMS_KEY_ID     = aws_kms_key.access_grant.key_id
    GETAUDITS_PUBLIC_API_USAGE_PLAN = "${local.name}-public"
    GETAUDITS_SIGN_UP_HASH_KEY      = random_password.keys["platform-sign-up"].result
  })
  # 022 FR-022-05: emails before a free trial ends, each morning at 09:00 in India.
  sweepers = {
    trials = { module = "trial_reminders", schedule = "cron(30 3 * * ? *)", environment = merge(local.email_environment, local.site_env) }
  }
  # Operator provisioning (feature 013): the migration function invites a new tenant's Owner.
  migrate_environment = { GETAUDITS_USER_POOL_ID = aws_cognito_user_pool.main.id }
  policy_statements = concat(local.sms_policy, local.email_statements, [
    {
      Effect   = "Allow"
      Action   = ["cognito-idp:AdminCreateUser", "cognito-idp:AdminGetUser", "cognito-idp:AdminSetUserPassword", "cognito-idp:AdminDisableUser", "cognito-idp:AdminEnableUser", "cognito-idp:AdminInitiateAuth", "cognito-idp:AdminRespondToAuthChallenge", "cognito-idp:AdminSetUserMFAPreference", "cognito-idp:AdminDeleteSoftwareToken"]
      Resource = aws_cognito_user_pool.main.arn
    },
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = "${local.arn_prefix}:secretsmanager:${var.region}:${local.account}:secret:${local.name}-razorpay-*" },
    { Effect = "Allow", Action = ["kms:Sign", "kms:GetPublicKey"], Resource = aws_kms_key.access_grant.arn },
    { Effect = "Allow", Action = "apigateway:GET", Resource = "${local.arn_prefix}:apigateway:${var.region}::/usageplans" },
    { Effect = "Allow", Action = "apigateway:POST", Resource = ["${local.arn_prefix}:apigateway:${var.region}::/apikeys", "${local.arn_prefix}:apigateway:${var.region}::/usageplans/*/keys"] },
    { Effect = "Allow", Action = ["apigateway:PATCH", "apigateway:DELETE"], Resource = "${local.arn_prefix}:apigateway:${var.region}::/apikeys/*" },
  ])
}

module "forms" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "forms"
  image_uri                  = local.image["forms"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  internal                   = true
  api_environment = merge(local.edge_env, local.access_jwks, local.email_environment, {
    GETAUDITS_TEMPLATE_REQUESTS_BUCKET = local.bucket_name["forms-requests"]
    GETAUDITS_PLATFORM_FUNCTION        = local.internal["platform"]
  }, var.support_email == "" ? {} : { GETAUDITS_SUPPORT_EMAIL = var.support_email })
  migrate_environment = merge(local.email_environment, var.support_email == "" ? {} : { GETAUDITS_SUPPORT_EMAIL = var.support_email })
  # 019 plan A4: the internal function signs question picture links for the audit run.
  event_environment = { GETAUDITS_TEMPLATE_REQUESTS_BUCKET = local.bucket_name["forms-requests"] }
  policy_statements = concat([local.bucket_rw["forms-requests"], local.invoke["platform"]], local.email_statements)
}

module "schedules" {
  source          = "../modules/service"
  alert_topic_arn = aws_sns_topic.alerts.arn
  service         = "schedules"
  http_functions = { public = { module = "public_main", environment = merge(local.access_jwks, {
    GETAUDITS_PLATFORM_FUNCTION = local.internal["platform"]
    GETAUDITS_AUDITS_FUNCTION   = local.internal["audits"]
  }) } }
  # The public app asks the platform and audits (011 plan A15).
  policy_statements          = [local.invoke["platform"], local.invoke["audits"]]
  image_uri                  = local.image["schedules"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  internal                   = true
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["schedules"].arn } }
  # Extends schedules' occurrences to 90 days ahead, daily at 02:00 UTC (004 plan A1).
  sweepers        = { extend = { module = "extend_app", schedule = "cron(0 2 * * ? *)", timeout = 900 } }
  api_environment = merge(local.edge_env, local.access_jwks)
}

module "audits" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "audits"
  http_functions             = { public = { module = "public_main", environment = local.access_jwks } }
  image_uri                  = local.image["audits"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  internal                   = true
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["audits"].arn } }
  api_environment = merge(local.edge_env, local.access_jwks, {
    GETAUDITS_AUDIT_FILES_BUCKET = local.bucket_name["audits-attachments"]
    GETAUDITS_PLATFORM_FUNCTION  = local.internal["platform"]
    GETAUDITS_FORMS_FUNCTION     = local.internal["forms"] # 019 plan A4: question pictures
  })
  event_environment = { GETAUDITS_AUDIT_FILES_BUCKET = local.bucket_name["audits-attachments"] }
  policy_statements = [local.bucket_rw["audits-attachments"], local.invoke["platform"], local.invoke["forms"]]
}

module "actions" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "actions"
  http_functions             = { public = { module = "public_main", environment = merge(local.access_jwks, { GETAUDITS_PLATFORM_FUNCTION = local.internal["platform"] }) } }
  image_uri                  = local.image["actions"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  internal                   = true
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["actions"].arn } }
  sweepers = {
    reminders = { module = "reminders_app", schedule = "rate(15 minutes)" }
    schedules = { module = "schedules_app", schedule = "rate(15 minutes)" }
  }
  api_environment = merge(local.edge_env, local.access_jwks, local.email_environment, {
    GETAUDITS_ACTION_FILES_BUCKET = local.bucket_name["actions-evidence"]
    GETAUDITS_THIRD_PARTY_SECRET  = random_password.keys["actions-third-party"].result
    GETAUDITS_PLATFORM_FUNCTION   = local.internal["platform"]
  })
  event_environment = {
    GETAUDITS_ACTION_FILES_BUCKET = local.bucket_name["actions-evidence"]
    GETAUDITS_PLATFORM_FUNCTION   = local.internal["platform"]
  }
  policy_statements = concat([local.bucket_rw["actions-evidence"], local.invoke["platform"]], local.email_statements)
}

module "reports" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "reports"
  image_uri                  = local.image["reports"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["reports"].arn } }
  api_environment            = merge(local.edge_env, local.access_jwks, local.reports_env)
  event_environment          = local.reports_env
  policy_statements          = [local.bucket_rw["reports-files"], local.invoke["audits"], local.invoke["platform"]]
}

# Email events from SES reach the notifications ses function through their own queue.
resource "aws_sqs_queue" "ses_dead" {
  name                      = "${local.name}-notifications-ses-dead"
  sqs_managed_sse_enabled   = true
  message_retention_seconds = 1209600
}

resource "aws_cloudwatch_metric_alarm" "ses_dead_letters" {
  alarm_name          = "${aws_sqs_queue.ses_dead.name}-messages"
  alarm_description   = "Email events reached the dead-letter queue after 5 tries; see the notifications ses function's log, fix the cause, then move them back."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.ses_dead.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_sqs_queue" "ses" {
  name                       = "${local.name}-notifications-ses"
  sqs_managed_sse_enabled    = true
  visibility_timeout_seconds = 360
  message_retention_seconds  = 345600
  redrive_policy             = jsonencode({ deadLetterTargetArn = aws_sqs_queue.ses_dead.arn, maxReceiveCount = 5 })
}

resource "aws_sqs_queue_policy" "ses" {
  queue_url = aws_sqs_queue.ses.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "sns.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.ses.arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_sns_topic.email_events.arn } }
    }]
  })
}

resource "aws_sns_topic_subscription" "ses" {
  topic_arn            = aws_sns_topic.email_events.arn
  protocol             = "sqs"
  endpoint             = aws_sqs_queue.ses.arn
  raw_message_delivery = true
}

module "notifications" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "notifications"
  image_uri                  = local.image["notifications"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  queue_functions = {
    consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["notifications"].arn }
    ses      = { module = "ses_app", queue_arn = aws_sqs_queue.ses.arn }
  }
  sweepers = {
    sweeper  = { module = "sweeper_app", schedule = "rate(15 minutes)" }
    webhooks = { module = "webhooks_app", schedule = "rate(1 minute)" }
  }
  api_environment   = merge(local.edge_env, local.access_jwks, local.notifications_env)
  event_environment = local.notifications_env
  policy_statements = concat([local.invoke["platform"]], local.email_statements)
}

module "analytics" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "analytics"
  http_functions             = { public = { module = "public_main", environment = merge(local.access_jwks, { GETAUDITS_SCHEDULES_FUNCTION = local.internal["schedules"] }) } }
  image_uri                  = local.image["analytics"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  internal                   = true
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["analytics"].arn } }
  api_environment            = merge(local.edge_env, local.access_jwks, local.analytics_env)
  event_environment          = merge(local.access_jwks, local.analytics_env)
  # The backfill in the migration app reads facts with the app role and the internal functions.
  migrate_uses_app_url = true
  migrate_environment  = local.analytics_env
  policy_statements    = [for s in ["audits", "schedules", "actions", "platform", "forms"] : local.invoke[s]]
}

module "workflows" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "workflows"
  image_uri                  = local.image["workflows"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["workflows"].arn } }
  sweepers                   = { sweeper = { module = "sweeper_app", schedule = "rate(15 minutes)" } }
  api_environment = merge(local.edge_env, local.access_jwks, {
    GETAUDITS_WORKFLOW_FILES_BUCKET = local.bucket_name["workflows-signatures"]
    GETAUDITS_PLATFORM_FUNCTION     = local.internal["platform"]
  })
  event_environment = { GETAUDITS_PLATFORM_FUNCTION = local.internal["platform"] }
  policy_statements = [local.bucket_rw["workflows-signatures"], local.invoke["platform"]]
}

module "media" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "media"
  image_uri                  = local.image["media"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  queue_functions            = { consumer = { module = "consumer_app", queue_arn = aws_sqs_queue.events["media"].arn } }
  api_environment            = merge(local.edge_env, local.access_jwks, local.media_env)
  event_environment          = local.media_env
  policy_statements          = [local.bucket_rw["media-reports"], local.invoke["audits"], local.invoke["actions"]]
}

module "copilot" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "copilot"
  image_uri                  = local.image["copilot"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  streaming                  = true
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  sweepers = {
    sweeper = { module = "sweeper_app", schedule = "rate(1 day)", environment = { GETAUDITS_UPLOADS_BUCKET = local.bucket_name["copilot-uploads"] } }
  }
  api_environment = merge(local.edge_env, local.access_jwks, local.ai_env, {
    GETAUDITS_UPLOADS_BUCKET     = local.bucket_name["copilot-uploads"]
    GETAUDITS_ANALYTICS_FUNCTION = local.internal["analytics"]
  })
  policy_statements = [
    local.bucket_rw["copilot-uploads"],
    local.invoke["analytics"],
    # Bedrock inference in ai_region only (research R3: the per-model ARN format is not
    # confirmed, so the statement is scoped to service, region and account).
    { Effect = "Allow", Action = "bedrock-mantle:CreateInference", Resource = "${local.arn_prefix}:bedrock-mantle:${local.ai_region}:${local.account}:*" },
    { Effect = "Deny", Action = "bedrock-mantle:CallWithBearerToken", Resource = "*" },
  ]
}

# 033: invitations by email. Accounts are made by the platform, which this service asks.
module "joining" {
  source                     = "../modules/service"
  alert_topic_arn            = aws_sns_topic.alerts.arn
  service                    = "joining"
  image_uri                  = local.image["joining"]
  master_password            = random_password.database.result
  name                       = local.name
  region                     = var.region
  subnet_ids                 = aws_subnet.private[*].id
  vpc_id                     = aws_vpc.main.id
  database_host              = local.database_host
  database_security_group_id = aws_security_group.database.id
  cognito_issuer             = local.issuer
  cognito_client_id          = aws_cognito_user_pool_client.web.id
  relay                      = true
  events_topic_arn           = aws_sns_topic.events.arn
  # Reminders before a link ends, each morning at 09:30 in India.
  sweepers = {
    sweeper = { module = "sweeper_main", schedule = "cron(0 4 * * ? *)", environment = local.joining_env }
  }
  api_environment   = merge(local.edge_env, local.access_jwks, local.joining_env)
  policy_statements = concat(local.email_statements, [local.invoke["platform"]])
}

locals {
  service_modules = {
    platform      = module.platform
    forms         = module.forms
    schedules     = module.schedules
    audits        = module.audits
    actions       = module.actions
    reports       = module.reports
    notifications = module.notifications
    analytics     = module.analytics
    workflows     = module.workflows
    media         = module.media
    copilot       = module.copilot
    joining       = module.joining
  }
}

output "api_domains" {
  description = "Pass back as api_domains to add the CloudFront routes (second apply)."
  value       = { for k, m in local.service_modules : k => m.api_domain }
}

output "functions" {
  description = "Function names for the repository variables the pipeline uses (runbook section 2)."
  value = { for k, m in local.service_modules : k => merge(
    { api = m.api_function.function_name, migrate = m.migrate_function_name },
    m.event_functions,
    { for f, fn in m.http_functions : f => fn.function_name },
  ) }
}

output "buckets" { value = local.bucket_name }
